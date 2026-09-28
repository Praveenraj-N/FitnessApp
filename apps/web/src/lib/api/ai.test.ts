import { describe, expect, it } from "vitest";

import { type CoachEvent, readCoachEvents } from "./ai";

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

async function collect(chunks: string[]): Promise<CoachEvent[]> {
  const events: CoachEvent[] = [];
  for await (const event of readCoachEvents(streamOf(chunks))) events.push(event);
  return events;
}

describe("readCoachEvents", () => {
  it("parses events split across network chunks", async () => {
    const events = await collect([
      'event: tool\ndata: {"type":"tool","name":"get_recent_meals","label":"your recent meals"}\n\nevent: del',
      'ta\ndata: {"type":"delta","text":"You ate "}\n\n',
      'event: delta\ndata: {"type":"delta","text":"idli ₹ and sambar."}\n',
      "\n",
    ]);
    expect(events).toEqual([
      { type: "tool", name: "get_recent_meals", label: "your recent meals" },
      { type: "delta", text: "You ate " },
      { type: "delta", text: "idli ₹ and sambar." },
    ]);
  });

  it("decodes multi-byte characters split between chunks", async () => {
    const bytes = new TextEncoder().encode('data: {"type":"delta","text":"कटोरी"}\n\n');
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(bytes.slice(0, 30));
        controller.enqueue(bytes.slice(30));
        controller.close();
      },
    });
    const events: CoachEvent[] = [];
    for await (const event of readCoachEvents(stream)) events.push(event);
    expect(events).toEqual([{ type: "delta", text: "कटोरी" }]);
  });
});
