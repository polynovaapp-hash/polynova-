const root = document.querySelector("[data-room-session]");
if (root) {
  const roomId = Number(root.dataset.roomId);
  const userId = Number(root.dataset.userId);
  const csrfToken = root.dataset.csrfToken;
  const roomType = root.dataset.roomType;
  const hasAudioRoom = roomType === "voice";
  const roomAllowsSharing = root.dataset.roomAllowsSharing === "true";
  const stateUrl = root.dataset.stateUrl;
  const signalsUrl = root.dataset.signalsUrl;
  const signalUrl = root.dataset.sendSignalUrl;
  const voiceUrl = root.dataset.voiceUrl;
  const statusNode = root.querySelector("[data-room-status]");
  const shareStatus = root.querySelector("[data-share-status]");
  const memberList = root.querySelector("[data-members-list]");
  const memberCount = root.querySelector("[data-member-count]");
  const audioPlayers = root.querySelector("[data-audio-players]");
  const displayContainer = root.querySelector("[data-shared-displays]");
  const micButton = root.querySelector("[data-mic-toggle]");
  const shareButton = root.querySelector("[data-share-start]");
  const peers = new Map();
  const remoteElements = new Map();
  let signalCursor = Number(root.dataset.initialCursor || 0);
  let localAudioStream = null;
  let screenStream = null;
  let audioContext = null;
  let analyzerFrame = 0;
  let sendingVoiceState = false;
  let lastSpeakingState = false;

  const message = (key) => root.dataset[key] || "";
  const setStatus = (text) => { if (statusNode) statusNode.textContent = text; };
  const setShareStatus = (text) => { if (shareStatus) shareStatus.textContent = text; };
  const csrfFetch = async (url, payload) => {
    const response = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`Room request failed (${response.status})`);
    return response.json();
  };
  const sendVoiceState = async (enabled, speaking = false) => {
    try { await csrfFetch(voiceUrl, { enabled, speaking }); }
    catch (_) { setStatus(message("connectionError")); }
  };
  const sendSignal = async (recipientId, type, payload) => {
    await csrfFetch(signalUrl, { recipient_id: recipientId, type, payload });
  };
  const closeRoomMedia = () => {
    cancelAnimationFrame(analyzerFrame);
    localAudioStream?.getTracks().forEach((track) => track.stop()); localAudioStream = null;
    screenStream?.getTracks().forEach((track) => track.stop()); screenStream = null;
    for (const peer of peers.values()) peer.pc.close();
    peers.clear();
    audioContext?.close(); audioContext = null;
    if (micButton) micButton.disabled = true;
    if (shareButton) shareButton.disabled = true;
  };

  const remoteMediaElement = (peerId, track) => {
    if (!remoteElements.has(peerId)) remoteElements.set(peerId, {});
    const group = remoteElements.get(peerId);
    const stream = new MediaStream([track]);
    if (track.kind === "audio") {
      let audio = group.audio;
      if (!audio) {
        audio = document.createElement("audio");
        audio.autoplay = true;
        audio.playsInline = true;
        audio.dataset.peerId = String(peerId);
        audioPlayers?.append(audio);
        group.audio = audio;
      }
      audio.srcObject = stream;
      audio.play().catch(() => setStatus(message("audioPlayback")));
      return;
    }
    if (track.kind === "video") {
      let figure = group.display;
      if (!figure) {
        figure = document.createElement("figure");
        figure.className = "shared-display-card";
        const video = document.createElement("video");
        video.autoplay = true;
        video.playsInline = true;
        video.muted = true;
        const caption = document.createElement("figcaption");
        caption.textContent = `${message("sharedDisplayLabel")} · ${message("sharedByLabel")} ${group.username || peerId}`;
        figure.append(video, caption);
        displayContainer?.append(figure);
        group.display = figure;
        group.video = video;
      }
      group.video.srcObject = stream;
      group.video.play().catch(() => {});
      track.addEventListener("ended", () => { group.display?.remove(); group.display = null; group.video = null; }, { once: true });
    }
  };

  const createPeer = (peerId, username = "") => {
    if (peers.has(peerId)) return peers.get(peerId);
    const pc = new RTCPeerConnection({ iceServers: [{ urls: "stun:stun.l.google.com:19302" }] });
    const state = {
      pc, polite: userId > peerId, makingOffer: false,
      ignoreOffer: false, settingRemoteAnswerPending: false,
    };
    peers.set(peerId, state);
    const addLocalTracks = (stream) => {
      if (!stream) return;
      for (const track of stream.getTracks()) {
        if (!pc.getSenders().some((sender) => sender.track === track)) pc.addTrack(track, stream);
      }
    };
    addLocalTracks(localAudioStream);
    addLocalTracks(screenStream);
    state.username = username;
    pc.ontrack = (event) => {
      state.username = username || state.username;
      remoteMediaElement(peerId, event.track);
    };
    pc.onicecandidate = (event) => {
      if (event.candidate) sendSignal(peerId, "ice", event.candidate.toJSON()).catch(() => {});
    };
    pc.onnegotiationneeded = async () => {
      try {
        state.makingOffer = true;
        await pc.setLocalDescription();
        await sendSignal(peerId, pc.localDescription.type, pc.localDescription.toJSON());
      } catch (_) {
        setStatus(message("connectionError"));
      } finally { state.makingOffer = false; }
    };
    pc.onconnectionstatechange = () => {
      if (["failed", "closed"].includes(pc.connectionState)) setStatus(message("connectionError"));
    };
    return state;
  };

  const handleSignal = async (signal) => {
    const state = createPeer(Number(signal.sender_id));
    const pc = state.pc;
    try {
      if (signal.type === "ice") {
        if (signal.payload && signal.payload.candidate && !state.ignoreOffer) {
          await pc.addIceCandidate(signal.payload);
        }
        return;
      }
      const description = signal.payload;
      const readyForOffer = !state.makingOffer && (pc.signalingState === "stable" || state.settingRemoteAnswerPending);
      const collision = description.type === "offer" && !readyForOffer;
      state.ignoreOffer = !state.polite && collision;
      if (state.ignoreOffer) return;
      if (collision && state.polite) await pc.setLocalDescription({ type: "rollback" });
      state.settingRemoteAnswerPending = description.type === "answer";
      await pc.setRemoteDescription(description);
      state.settingRemoteAnswerPending = false;
      if (description.type === "offer") {
        await pc.setLocalDescription();
        await sendSignal(Number(signal.sender_id), pc.localDescription.type, pc.localDescription.toJSON());
      }
    } catch (_) {
      if (!state.ignoreOffer) setStatus(message("connectionError"));
    }
  };

  const syncPeers = async () => {
    try {
      const response = await fetch(stateUrl, { credentials: "same-origin" });
      if (response.status === 403 || response.status === 404) {
        closeRoomMedia();
        setStatus(message("connectionError"));
        setShareStatus(message("shareRevoked"));
        return;
      }
      if (!response.ok) throw new Error("state");
      const state = await response.json();
      const activeIds = new Set(state.members.filter((person) => person.id !== userId).map((person) => person.id));
      for (const person of state.members) {
        if (person.id === userId) continue;
        const peer = peers.get(person.id);
        if (peer) peer.username = person.username;
        if (hasAudioRoom || roomAllowsSharing) createPeer(person.id, person.username);
      }
      for (const [peerId, peer] of peers) {
        if (!activeIds.has(peerId)) {
          peer.pc.close(); peers.delete(peerId);
          const elements = remoteElements.get(peerId);
          elements?.audio?.remove(); elements?.display?.remove(); remoteElements.delete(peerId);
        }
      }
      if (memberList) {
        const existing = new Map([...memberList.querySelectorAll("[data-member-id]")].map((item) => [Number(item.dataset.memberId), item]));
        for (const person of state.members) {
          let item = existing.get(person.id);
          if (!item) {
            item = document.createElement("li"); item.dataset.memberId = String(person.id);
            const avatar = document.createElement("span"); avatar.className = "room-member-avatar";
            const name = document.createElement("span"); name.className = "room-member-name";
            const memberState = document.createElement("span"); memberState.className = "room-member-state"; memberState.dataset.memberState = "";
            item.append(avatar, name, memberState); memberList.append(item);
          }
          item.querySelector(".room-member-avatar").textContent = person.username.slice(0, 1).toUpperCase();
          item.querySelector(".room-member-name").textContent = `${person.username}${person.is_host ? ` · ${message("hostLabel") || "Host"}` : ""}`;
          item.querySelector("[data-member-state]").textContent = person.is_speaking ? message("speakingLabel") : (person.voice_enabled ? message("connectedLabel") : message("mutedLabel"));
          if (roomType === "quiz" && person.quiz_total) {
            let score = item.querySelector(".room-member-score");
            if (!score) { score = document.createElement("span"); score.className = "room-member-score"; item.append(score); }
            score.textContent = `${person.score} / ${person.quiz_total}`;
          }
          existing.delete(person.id);
        }
        for (const stale of existing.values()) stale.remove();
        if (memberCount) memberCount.textContent = String(state.members.length);
      }
      const self = state.members.find((person) => person.id === userId);
      if (self) {
        root.dataset.screenShareAllowed = self.screen_share_allowed ? "true" : "false";
        if (shareButton) shareButton.disabled = !self.screen_share_allowed;
        if (!self.screen_share_allowed && screenStream) stopScreenShare(true);
      }
    } catch (_) { setStatus(message("connectionError")); }
  };

  const pollSignals = async () => {
    try {
      const response = await fetch(`${signalsUrl}?after=${signalCursor}`, { credentials: "same-origin" });
      if (!response.ok) throw new Error("signals");
      const data = await response.json();
      for (const signal of data.signals) {
        signalCursor = Math.max(signalCursor, Number(signal.id));
        await handleSignal(signal);
      }
    } catch (_) { setStatus(message("connectionError")); }
  };

  const startSpeakingMeter = async () => {
    if (!localAudioStream || !window.AudioContext) return;
    try {
      audioContext = new AudioContext();
      await audioContext.resume();
      const source = audioContext.createMediaStreamSource(localAudioStream);
      const analyser = audioContext.createAnalyser(); analyser.fftSize = 512;
      source.connect(analyser);
      const data = new Uint8Array(analyser.fftSize);
      const sample = () => {
        analyser.getByteTimeDomainData(data);
        const rms = Math.sqrt(data.reduce((sum, item) => sum + ((item - 128) / 128) ** 2, 0) / data.length);
        const enabled = localAudioStream?.getAudioTracks().some((track) => track.enabled) || false;
        const speaking = enabled && rms > 0.045;
        if (speaking !== lastSpeakingState && !sendingVoiceState) {
          lastSpeakingState = speaking; sendingVoiceState = true;
          sendVoiceState(enabled, speaking).finally(() => { sendingVoiceState = false; });
        }
        analyzerFrame = requestAnimationFrame(sample);
      };
      sample();
    } catch (_) { /* Audio level analysis is optional; microphone audio remains available. */ }
  };

  const toggleMicrophone = async () => {
    if (!navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) {
      setStatus(message("micUnavailable")); return;
    }
    if (!localAudioStream) {
      try {
        localAudioStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        localAudioStream.getAudioTracks().forEach((track) => { track.enabled = true; });
        for (const peer of peers.values()) {
          for (const track of localAudioStream.getTracks()) {
            if (!peer.pc.getSenders().some((sender) => sender.track === track)) peer.pc.addTrack(track, localAudioStream);
          }
        }
        setStatus(message("connectedLabel"));
        if (micButton) micButton.textContent = message("micMuteLabel");
        await sendVoiceState(true, false);
        startSpeakingMeter();
      } catch (error) {
        setStatus(error?.name === "NotAllowedError" || error?.name === "PermissionDeniedError" ? message("micDenied") : message("micUnavailable"));
      }
      return;
    }
    const enabled = !localAudioStream.getAudioTracks().some((track) => track.enabled);
    localAudioStream.getAudioTracks().forEach((track) => { track.enabled = enabled; });
    lastSpeakingState = false;
    setStatus(enabled ? message("connectedLabel") : message("mutedLabel"));
    if (micButton) micButton.textContent = enabled ? message("micMuteLabel") : message("micUnmuteLabel");
    await sendVoiceState(enabled, false);
  };

  const stopScreenShare = (revoked = false) => {
    if (!screenStream) return;
    const tracks = screenStream.getTracks();
    for (const peer of peers.values()) {
      for (const sender of peer.pc.getSenders()) if (tracks.includes(sender.track)) peer.pc.removeTrack(sender);
    }
    tracks.forEach((track) => track.stop());
    screenStream = null;
    if (shareButton) { shareButton.disabled = false; shareButton.textContent = message("shareStartLabel"); }
    if (revoked) setShareStatus(message("shareRevoked"));
    else setShareStatus("");
  };

  const startScreenShare = async () => {
    if (root.dataset.screenShareAllowed !== "true") { setShareStatus(message("shareRevoked")); return; }
    if (!navigator.mediaDevices?.getDisplayMedia || !window.isSecureContext || !window.RTCPeerConnection) {
      setShareStatus(message("shareUnavailable")); return;
    }
    try {
      screenStream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      for (const peer of peers.values()) {
        for (const track of screenStream.getTracks()) {
          if (!peer.pc.getSenders().some((sender) => sender.track === track)) peer.pc.addTrack(track, screenStream);
        }
      }
      if (shareButton) { shareButton.disabled = false; shareButton.textContent = message("shareStopLabel"); }
      setShareStatus(message("sharedDisplayLabel"));
      screenStream.getVideoTracks()[0]?.addEventListener("ended", () => stopScreenShare(false), { once: true });
    } catch (error) {
      screenStream = null;
      setShareStatus(error?.name === "NotAllowedError" ? message("shareDenied") : message("shareUnavailable"));
    }
  };

  micButton?.addEventListener("click", toggleMicrophone);
  shareButton?.addEventListener("click", () => screenStream ? stopScreenShare(false) : startScreenShare());
  void syncPeers(); void pollSignals();
  window.setInterval(syncPeers, 2500);
  window.setInterval(pollSignals, 600);
  window.addEventListener("pagehide", () => {
    closeRoomMedia();
  }, { once: true });
}
