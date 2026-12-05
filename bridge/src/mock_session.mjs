import { encodeEvent, encodePcmFrame, encodeShutdown, encodeChatMessageEvent } from "./ipc.mjs";
import { writeLine } from "./tcp_client.mjs";

/** Emit a short synthetic multi-speaker session over IPC (no SDK). */
export async function runMockSession(socket, { sampleRate = 16000, sessionHooks = null } = {}) {
  if (sessionHooks) {
    sessionHooks.onChatSend = async (text) => {
      writeLine(
        socket,
        encodeChatMessageEvent({
          message_id: `mock-bot-${Date.now()}`,
          text,
          created_at: new Date().toISOString(),
          participant_id: "scribe-bot",
          participant_name: "Протоколист (запись)",
          source: "mock",
        }),
      );
    };
    sessionHooks.onSetPcmCapture = async (enabled) => {
      sessionHooks.pcmCaptureEnabled = enabled;
    };
    sessionHooks.onLeaveRoom = async (_endConference) => {
      sessionHooks.leaveRequested = true;
      writeLine(socket, encodeEvent({ type: "meeting_ended", detail: { reason: "leave_room" } }));
      writeLine(socket, encodeShutdown());
    };
  }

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

  // Synthetic chat (fixture for chat store / command tests).
  writeLine(
    socket,
    encodeChatMessageEvent({
      message_id: "mock-msg-1",
      text: "привет",
      created_at: new Date().toISOString(),
      participant_id: "alice",
      participant_name: "Алиса",
      source: "mock",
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
    if (sessionHooks && sessionHooks.pcmCaptureEnabled === false) {
      continue;
    }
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

  // Brief dwell so duplex control frames (python→bridge) can be delivered
  // before index.mjs closes the control reader / socket.
  await new Promise((r) => setTimeout(r, 150));
}
