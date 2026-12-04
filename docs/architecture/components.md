# C3 — Components

**Status:** proposed (pending ADR)

## Jazz Bridge (Node/Electron or Chromium)

```mermaid
C4Component
    title Jazz Bridge — Components (proposed)

    Container_Boundary(bridge, "Jazz Bridge") {
        Component(session, "Session Controller", "JS", "Join/leave, reconnect, bot display name, disclosure message if chat available")
        Component(roster, "Roster Tracker", "JS", "Participant join/leave/rename → events")
        Component(audio, "Per-track Audio Capture", "Web Audio / Worklet", "Separate MediaStreamTrack → PCM 16 kHz mono frames")
        Component(transport, "Local Transport Client", "WS or stdio", "Frames + events to Python pipeline")
    }

    Component_Ext(sdk, "SaluteJazz Web SDK", "Vendor")
    Component_Ext(pipe, "Python Pipeline", "Python")

    Rel(session, sdk, "Auth / room join")
    Rel(roster, sdk, "Participant events")
    Rel(audio, sdk, "Media tracks")
    Rel(session, transport, "Lifecycle signals")
    Rel(roster, transport, "Roster events")
    Rel(audio, transport, "PCM chunks")
    Rel(transport, pipe, "Local channel")
```

## Python Pipeline

```mermaid
C4Component
    title Python Pipeline — Components (proposed)

    Container_Boundary(py, "Python Pipeline") {
        Component(ingest, "Ingest Server", "Python", "Accept PCM + events from bridge")
        Component(vad, "VAD / Segmenter", "Python", "Silence trim; N-second / speech segments")
        Component(asr, "ASR Worker Pool", "Python", "CPU ASR per participant queue (model TBD via ADR)")
        Component(transcript, "Transcript Writer", "Python", "Incremental transcript.md / transcript.jsonl")
        Component(protocol, "Protocol Builder", "Python", "LLM provider interface → protocol.md (+ optional structured JSON)")
        Component(meetings, "Meeting Store IO", "Python", "participants.json, events.jsonl, metadata")
    }

    Rel(ingest, vad, "PCM per participant")
    Rel(ingest, meetings, "Roster / lifecycle events")
    Rel(vad, asr, "Segments")
    Rel(asr, transcript, "Partial / final text")
    Rel(transcript, meetings, "Flush to disk")
    Rel(transcript, protocol, "Full timeline after meeting")
    Rel(protocol, meetings, "Write protocol artifacts")
```
