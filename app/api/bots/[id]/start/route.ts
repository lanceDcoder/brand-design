import { db } from "@/db";
import { accounts, auditLogs, bots } from "@/db/schema";
import { ensureSeeded } from "@/lib/forex/service";
import { eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function POST(
  _req: NextRequest,
  context: { params: Promise<{ id: string }> }
) {
  await ensureSeeded();
  const { id } = await context.params;
  const [acct] = await db.select().from(accounts).limit(1);
  if (acct?.emergencyStop) {
    return NextResponse.json(
      { error: "Cannot start bot while Global Emergency Stop is active" },
      { status: 403 }
    );
  }

  const [bot] = await db.select().from(bots).where(eq(bots.id, id)).limit(1);
  if (!bot) {
    return NextResponse.json({ error: "Bot not found" }, { status: 404 });
  }

  await db
    .update(bots)
    .set({ status: "RUNNING", lastError: null, updatedAt: new Date() })
    .where(eq(bots.id, id));

  await db.insert(auditLogs).values({
    category: "trading",
    severity: "INFO",
    subsystem: "BotManager",
    action: `Started bot ${bot.name} (${id})`,
    botId: id,
    strategy: bot.strategy,
    environment: bot.environment,
  });

  return NextResponse.json({ id, status: "RUNNING" });
}
