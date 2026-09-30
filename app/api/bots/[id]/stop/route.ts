import { db } from "@/db";
import { auditLogs, bots } from "@/db/schema";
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
  const [bot] = await db.select().from(bots).where(eq(bots.id, id)).limit(1);
  if (!bot) {
    return NextResponse.json({ error: "Bot not found" }, { status: 404 });
  }

  await db.update(bots).set({ status: "STOPPED", updatedAt: new Date() }).where(eq(bots.id, id));
  await db.insert(auditLogs).values({
    category: "trading",
    severity: "INFO",
    subsystem: "BotManager",
    action: `Stopped bot ${bot.name} (${id})`,
    botId: id,
    strategy: bot.strategy,
    environment: bot.environment,
  });

  return NextResponse.json({ id, status: "STOPPED" });
}
