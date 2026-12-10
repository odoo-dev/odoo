import { computed, onWillUnmount, proxy, useOnChange } from "@odoo/owl";

import { CallPermissionDeniedDialog } from "@mail/discuss/call/common/call_permission_denied_dialog";
import { monitorAudio } from "@mail/utils/common/media_monitoring";
import { closeStream } from "@mail/utils/common/misc";
import { Mutex } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { url } from "@web/core/utils/urls";

/**
 * Plays the microphone back on the selected speakers whenever it would be open
 * in a call: above the voice activation threshold, or while the push-to-talk
 * key is held. During a call, the call is muted and deafened for the duration
 * of the test, then restored unless the user changed it meanwhile.
 */
export function useMicrophoneTest() {
    const store = useService("mail.store");
    const rtc = useService("discuss.rtc");
    const mutex = new Mutex();
    /** @type {HTMLAudioElement|undefined} */
    let audioEl;
    /** @type {{ hasDeafened: boolean, hasMuted: boolean, isApplied: boolean }|undefined} */
    let callChanges;
    let isUnmounted = false;
    /** @type {Promise<Function|undefined>|undefined} */
    let monitorPromise;
    /** @type {number|undefined} */
    let releaseTimeout;
    /** @type {MediaStream|undefined} */
    let stream;
    const state = proxy({
        isAboveThreshold: false,
        isActive: false,
        isPttHeld: false,
        isReady: true,
        /** normalized volume of the microphone, from 0 to 1 */
        value: 0,
        // with push-to-talk nothing gets through until the key is held
        level: computed(() => (store.settings.usePushToTalk && !state.isPttHeld ? 0 : state.value)),
        setPttHeld,
        toggle,
    });
    const isOpen = computed(
        () =>
            state.isActive &&
            (store.settings.usePushToTalk ? state.isPttHeld : state.isAboveThreshold)
    );
    function startMonitor() {
        monitorPromise = monitorAudio(stream.getAudioTracks()[0], {
            onThreshold: (isAboveThreshold) => (state.isAboveThreshold = isAboveThreshold),
            onTic: (value) => (state.value = value),
            volumeThreshold: store.settings.voiceActivationThreshold,
        }).catch(() => {
            // without audio context the level is unknown, so the mic stays open
            state.isAboveThreshold = true;
        });
        return monitorPromise;
    }
    async function stopMonitor() {
        const disconnect = await monitorPromise;
        monitorPromise = undefined;
        await disconnect?.();
    }
    async function openMicrophone() {
        try {
            stream = await navigator.mediaDevices.getUserMedia({
                audio: store.settings.audioConstraints,
            });
        } catch {
            store.dialog.add(CallPermissionDeniedDialog, { permissionType: "microphone" });
            return;
        }
        audioEl = new window.Audio();
        audioEl.muted = !isOpen();
        audioEl.srcObject = stream;
        await Promise.all([
            audioEl.setSinkId?.(store.settings.audioOutputDeviceId).catch(() => {}),
            startMonitor(),
        ]);
        audioEl.play().catch(() => {});
    }
    async function closeMicrophone() {
        await stopMonitor();
        closeStream(stream);
        stream = undefined;
        if (audioEl) {
            audioEl.srcObject = null;
            audioEl = undefined;
        }
    }
    async function start() {
        await openMicrophone();
        if (!stream) {
            return;
        }
        if (isUnmounted) {
            await closeMicrophone();
            return;
        }
        const session = rtc.selfSession;
        if (session) {
            callChanges = {
                hasDeafened: !session.is_deaf,
                hasMuted: !session.is_muted,
                isApplied: session.is_deaf && session.is_muted,
            };
            if (callChanges.hasMuted) {
                await rtc.mute();
            }
            if (callChanges.hasDeafened) {
                await rtc.deafen();
            }
        }
        state.isActive = true;
    }
    async function stop() {
        clearTimeout(releaseTimeout);
        Object.assign(state, {
            isAboveThreshold: false,
            isActive: false,
            isPttHeld: false,
            value: 0,
        });
        await closeMicrophone();
        const changes = callChanges;
        callChanges = undefined;
        if (!changes || !rtc.selfSession) {
            return;
        }
        if (changes.hasDeafened) {
            await rtc.undeafen();
        }
        if (changes.hasMuted) {
            await rtc.unmute();
        }
    }
    function stopIfActive() {
        return mutex.exec(() => state.isActive && stop());
    }
    function toggle() {
        if (!state.isReady) {
            return;
        }
        state.isReady = false;
        return mutex.exec(async () => {
            try {
                await (state.isActive ? stop() : start());
            } finally {
                state.isReady = true;
            }
        });
    }
    /** @param {boolean} isHeld */
    function setPttHeld(isHeld) {
        if (!state.isActive) {
            return;
        }
        clearTimeout(releaseTimeout);
        if (isHeld) {
            state.isPttHeld = true;
            return;
        }
        releaseTimeout = setTimeout(() => (state.isPttHeld = false), rtc.getPttReleaseDelay());
    }
    const restartMonitor = useDebounced(
        () =>
            mutex.exec(async () => {
                if (state.isActive) {
                    await stopMonitor();
                    await startMonitor();
                }
            }),
        500
    );
    // block bodies, a returned value would be taken as the effect cleanup
    useOnChange(
        () => [store.settings.voiceActivationThreshold],
        () => {
            restartMonitor();
        },
        { initialRun: false }
    );
    useOnChange(
        () => [store.settings.audioInputDeviceId],
        () => {
            mutex.exec(async () => {
                if (!state.isActive) {
                    return;
                }
                await closeMicrophone();
                await openMicrophone();
                if (!stream) {
                    await stop();
                }
            });
        },
        { initialRun: false }
    );
    useOnChange(
        () => [store.settings.audioOutputDeviceId],
        (deviceId) => {
            audioEl?.setSinkId?.(deviceId).catch(() => {});
        },
        { initialRun: false }
    );
    useOnChange(
        () => [isOpen()],
        (isOpen) => {
            if (audioEl) {
                audioEl.muted = !isOpen;
            }
        },
        { initialRun: false }
    );
    useOnChange(
        () => [rtc.selfSession, rtc.selfSession?.is_muted, rtc.selfSession?.is_deaf],
        (session, isMuted, isDeaf) => {
            if (!callChanges) {
                if (session && state.isActive) {
                    // a call joined during the test is not muted, so it would get the playback
                    stopIfActive();
                }
                return;
            }
            if (session && isMuted && isDeaf) {
                // a call hosted by another tab is muted asynchronously
                callChanges.isApplied = true;
                return;
            }
            if (callChanges.isApplied || !session) {
                // the user changed the call meanwhile, so stopping must not restore it
                callChanges = undefined;
                stopIfActive();
            }
        },
        { initialRun: false }
    );
    onWillUnmount(() => {
        isUnmounted = true;
        stopIfActive();
    });
    return state;
}

/**
 * Plays a short sound once on the selected speakers.
 */
export function useSpeakerTest() {
    const store = useService("mail.store");
    let audio;
    const state = proxy({ isActive: false, toggle });
    function stop() {
        audio?.pause();
        state.isActive = false;
    }
    async function play() {
        if (!audio) {
            audio = new window.Audio();
            const ext = audio.canPlayType("audio/ogg; codecs=vorbis") ? ".ogg" : ".mp3";
            audio.src = url(`/mail/static/src/audio/ting${ext}`);
            audio.volume = 0.75;
            audio.addEventListener("ended", stop);
        }
        audio.currentTime = 0;
        state.isActive = true;
        await audio.setSinkId?.(store.settings.audioOutputDeviceId).catch(() => {});
        if (state.isActive) {
            audio.play().catch((error) => {
                // stopped before it started, so stop already ran
                if (error.name !== "AbortError") {
                    stop();
                }
            });
        }
    }
    function toggle() {
        return state.isActive ? stop() : play();
    }
    onWillUnmount(stop);
    return state;
}
