import { db } from "@/db";
import { strategies } from "@/db/schema";
import { ensureSeeded } from "@/lib/forex/service";
import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function GET() {
  await ensureSeeded();
  const rows = await db.select().from(strategies);
  return NextResponse.json({ strategies: rows });
}
