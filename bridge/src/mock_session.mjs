import { encodeEvent, encodePcmFrame, encodeShutdown, encodeChatMessageEvent } from "./ipc.mjs";
import { writeLine } from "./tcp_client.mjs";

/**
 * Emit a short synthetic multi-speaker session over IPC (no SDK).
 *
 * @param {import("node:net").Socket} socket
 * @param {{
 *   sampleRate?: number,
 *   sessionHooks?: object | null,
 *   scenario?: "default" | "leave_before_join" | "double_leave" | "same_name_join",
 *   dwellMs?: number,
 * }} [opts]
 */
export async function runMockSession(
  socket,
  { sampleRate = 16000, sessionHooks = null, scenario = "default", dwellMs = 150 } = {},
) {
  let mockDisplayName = "Протоколист (запись)";
  let leftOnce = false;

  const emitLeave = () => {
    if (leftOnce) {
      // Idempotent: second leave_room must not emit another meeting_ended/shutdown.
      return;
    }
    leftOnce = true;
    if (sessionHooks) sessionHooks.leaveRequested = true;
    writeLine(socket, encodeEvent({ type: "meeting_ended", detail: { reason: "leave_room" } }));
    writeLine(socket, encodeShutdown());
  };

  if (sessionHooks) {
    sessionHooks.onChatSend = async (text) => {
      writeLine(
        socket,
        encodeChatMessageEvent({
          message_id: `mock-bot-${Date.now()}`,
          text,
          created_at: new Date().toISOString(),
          participant_id: "scribe-bot",
          participant_name: mockDisplayName,
          source: "mock",
        }),
      );
    };
    sessionHooks.onSetDisplayName = async (name) => {
      const next = String(name || "").trim();
      if (!next) {
        console.error("[control] set_display_name failed: empty_name");
        writeLine(
          socket,
          encodeEvent({
            type: "bridge_status",
            detail: { phase: "display_name_failed", ok: false, reason: "empty_name" },
          }),
        );
        return;
      }
      const before = mockDisplayName;
      mockDisplayName = next;
      console.log(
        `[control] set_display_name ok: ${JSON.stringify({
          ok: true,
          before,
          after: next,
          via: "mock",
        })}`,
      );
      writeLine(
        socket,
        encodeEvent({
          type: "bridge_status",
          detail: {
            phase: "display_name_set",
            ok: true,
            observed: true,
            before,
            after: next,
            name: next.slice(0, 80),
            tried: [{ via: "mock", ok: true }],
          },
        }),
      );
    };
    sessionHooks.onSetPcmCapture = async (enabled) => {
      sessionHooks.pcmCaptureEnabled = enabled;
    };
    sessionHooks.onLeaveRoom = async (_endConference) => {
      emitLeave();
    };
  }

  // Race: control leave arrived before session hooks / join completed.
  if (scenario === "leave_before_join" || (sessionHooks && sessionHooks.leaveRequested)) {
    emitLeave();
    await new Promise((r) => setTimeout(r, dwellMs));
    return;
  }

  writeLine(socket, encodeEvent({ type: "meeting_started", detail: { mode: "mock", scenario } }));

  if (scenario === "same_name_join") {
    // Two distinct participant_ids share one display name (roster keys by id).
    writeLine(
      socket,
      encodeEvent({
        type: "participant_joined",
        participant_id: "alice-a",
        participant_name: "Алиса",
      }),
    );
    writeLine(
      socket,
      encodeEvent({
        type: "participant_joined",
        participant_id: "alice-b",
        participant_name: "Алиса",
      }),
    );
  } else {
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
  }

  // Synthetic chat (fixture for chat store / command tests).
  writeLine(
    socket,
    encodeChatMessageEvent({
      message_id: "mock-msg-1",
      text: "привет",
      created_at: new Date().toISOString(),
      participant_id: scenario === "same_name_join" ? "alice-a" : "alice",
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
  const pidA = scenario === "same_name_join" ? "alice-a" : "alice";
  const pidB = scenario === "same_name_join" ? "alice-b" : "bob";
  for (let i = 0; i < 4; i++) {
    if (sessionHooks && (sessionHooks.pcmCaptureEnabled === false || sessionHooks.leaveRequested || leftOnce)) {
      break;
    }
    writeLine(
      socket,
      encodePcmFrame({
        participant_id: pidA,
        seq: seq++,
        sample_rate: sampleRate,
        pcm16_le: tone,
      }),
    );
    writeLine(
      socket,
      encodePcmFrame({
        participant_id: pidB,
        seq: seq++,
        sample_rate: sampleRate,
        pcm16_le: i % 2 === 0 ? tone : silence,
      }),
    );
  }

  if (scenario === "double_leave") {
    emitLeave();
    emitLeave(); // second must be no-op
    await new Promise((r) => setTimeout(r, dwellMs));
    return;
  }

  if (!leftOnce) {
    writeLine(socket, encodeEvent({ type: "meeting_ended" }));
    writeLine(socket, encodeShutdown());
  }

  // Brief dwell so duplex control frames (python→bridge) can be delivered
  // before index.mjs closes the control reader / socket.
  await new Promise((r) => setTimeout(r, dwellMs));
}
