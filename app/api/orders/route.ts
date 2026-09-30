import { db } from "@/db";
import { orders } from "@/db/schema";
import { ensureSeeded } from "@/lib/forex/service";
import { desc } from "drizzle-orm";
import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  await ensureSeeded();
  const rows = await db.select().from(orders).orderBy(desc(orders.createdAt)).limit(100);
  return NextResponse.json({ orders: rows });
}
