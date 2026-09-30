import { db } from "@/db";
import { auditLogs, bots, positions } from "@/db/schema";
import { ensureSeeded } from "@/lib/forex/service";
import { eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function PUT(
  req: NextRequest,
  context: { params: Promise<{ id: string }> }
) {
  await ensureSeeded();
  const { id } = await context.params;
  const body = await req.json();

  const [existing] = await db.select().from(bots).where(eq(bots.id, id)).limit(1);
  if (!existing) {
    return NextResponse.json({ error: "Bot not found" }, { status: 404 });
  }

  const newConfigVersion = existing.configVersion + 1;
  const updatedConfig = body.configuration
    ? { ...existing.configuration, ...body.configuration }
    : existing.configuration;

  await db
    .update(bots)
    .set({
      name: typeof body.name === "string" && body.name.trim() ? body.name.trim() : existing.name,
      riskPerTradePct:
        typeof body.riskPerTradePct === "number" ? body.riskPerTradePct : existing.riskPerTradePct,
      maxPositions:
        typeof body.maxPositions === "number" ? body.maxPositions : existing.maxPositions,
      maxDailyLossPct:
        typeof body.maxDailyLossPct === "number" ? body.maxDailyLossPct : existing.maxDailyLossPct,
      maxSpreadPips:
        typeof body.maxSpreadPips === "number" ? body.maxSpreadPips : existing.maxSpreadPips,
      configuration: updatedConfig,
      configVersion: newConfigVersion,
      updatedAt: new Date(),
    })
    .where(eq(bots.id, id));

  await db.insert(auditLogs).values({
    category: "audit",
    severity: "INFO",
    subsystem: "BotManager",
    action: `Updated configuration for bot ${existing.name} (${id}) -> Config Version v${newConfigVersion}`,
    botId: id,
    strategy: existing.strategy,
    environment: existing.environment,
  });

  const [updated] = await db.select().from(bots).where(eq(bots.id, id)).limit(1);
  return NextResponse.json(updated);
}

export async function DELETE(
  _req: NextRequest,
  context: { params: Promise<{ id: string }> }
) {
  await ensureSeeded();
  const { id } = await context.params;

  const [existing] = await db.select().from(bots).where(eq(bots.id, id)).limit(1);
  if (!existing) {
    return NextResponse.json({ error: "Bot not found" }, { status: 404 });
  }

  if (existing.status === "RUNNING") {
    return NextResponse.json(
      { error: "Cannot delete a RUNNING bot. Stop the bot before deleting." },
      { status: 400 }
    );
  }

  const openPos = await db.select().from(positions).where(eq(positions.botId, id));
  if (openPos.length > 0) {
    return NextResponse.json(
      { error: "Cannot delete bot while it still has open positions." },
      { status: 400 }
    );
  }

  await db.delete(bots).where(eq(bots.id, id));
  await db.insert(auditLogs).values({
    category: "audit",
    severity: "WARNING",
    subsystem: "BotManager",
    action: `Deleted bot ${existing.name} (${id})`,
    botId: id,
  });

  return NextResponse.json({ deleted: true, id });
}
