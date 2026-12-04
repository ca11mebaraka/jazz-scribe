import { encodeEvent, encodePcmFrame, encodeShutdown } from "./ipc.mjs";
import { writeLine } from "./tcp_client.mjs";

/** Emit a short synthetic multi-speaker session over IPC (no SDK). */
export async function runMockSession(socket, { sampleRate = 16000 } = {}) {
  writeLine(socket, encodeEvent({ type: "meeting_started", detail: { mode: "mock" } }));
  writeLine(
    socket,
    encodeEvent({
      type: "participant_joined",
      participant_id: "alice",
      participant_name: "Алиса",
    }),
  );
  writeLine(
    socket,
    encodeEvent({
      type: "participant_joined",
      participant_id: "bob",
      participant_name: "Боб",
    }),
  );

  const silence = Buffer.alloc(sampleRate * 2 * 0.25); // 250ms silence
  const tone = Buffer.alloc(sampleRate * 2 * 0.5);
  for (let i = 0; i < tone.length / 2; i++) {
    const sample = Math.floor(8000 * Math.sin((2 * Math.PI * 440 * i) / sampleRate));
    tone.writeInt16LE(sample, i * 2);
  }

  let seq = 0;
  for (let i = 0; i < 4; i++) {
    writeLine(
      socket,
      encodePcmFrame({
        participant_id: "alice",
        seq: seq++,
        sample_rate: sampleRate,
        pcm16_le: tone,
      }),
    );
    writeLine(
      socket,
      encodePcmFrame({
        participant_id: "bob",
        seq: seq++,
        sample_rate: sampleRate,
        pcm16_le: i % 2 === 0 ? tone : silence,
      }),
    );
  }

  writeLine(socket, encodeEvent({ type: "meeting_ended" }));
  writeLine(socket, encodeShutdown());
}
