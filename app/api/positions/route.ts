import { db } from "@/db";
import { positions } from "@/db/schema";
import { closePositionById, ensureSeeded } from "@/lib/forex/service";
import { desc, eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  await ensureSeeded();
  const rows = await db.select().from(positions).orderBy(desc(positions.openedAt));
  return NextResponse.json({ positions: rows });
}

export async function POST(req: NextRequest) {
  await ensureSeeded();
  const body = await req.json();
  const action = String(body.action || "CLOSE").toUpperCase();
  const positionId = String(body.positionId || "");

  if (!positionId) {
    return NextResponse.json({ error: "positionId is required" }, { status: 400 });
  }

  if (action === "CLOSE") {
    try {
      const closed = await closePositionById(positionId, body.notes);
      return NextResponse.json({ closed: true, ...closed });
    } catch (err) {
      return NextResponse.json(
        { error: err instanceof Error ? err.message : "Failed to close position" },
        { status: 400 }
      );
    }
  }

  if (action === "MODIFY") {
    const updates: Partial<typeof positions.$inferInsert> = { updatedAt: new Date() };
    if (typeof body.stopLoss === "number") updates.stopLoss = body.stopLoss;
    if (typeof body.takeProfit === "number") updates.takeProfit = body.takeProfit;
    await db.update(positions).set(updates).where(eq(positions.id, positionId));
    return NextResponse.json({ modified: true, positionId });
  }

  return NextResponse.json({ error: "Unsupported action" }, { status: 400 });
}
