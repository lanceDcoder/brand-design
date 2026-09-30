import { db } from "@/db";
import { trades } from "@/db/schema";
import { ensureSeeded } from "@/lib/forex/service";
import { desc, eq } from "drizzle-orm";
import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  await ensureSeeded();
  const rows = await db.select().from(trades).orderBy(desc(trades.timestamp)).limit(200);
  return NextResponse.json({ trades: rows });
}

export async function PUT(req: NextRequest) {
  await ensureSeeded();
  const body = await req.json();
  const tradeId = String(body.id || "");
  if (!tradeId) {
    return NextResponse.json({ error: "Trade id is required" }, { status: 400 });
  }
  await db
    .update(trades)
    .set({
      notes: typeof body.notes === "string" ? body.notes : undefined,
      tags: typeof body.tags === "string" ? body.tags : undefined,
    })
    .where(eq(trades.id, tradeId));
  return NextResponse.json({ updated: true, id: tradeId });
}
