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
    const state = proxy({
        isAboveThreshold: false,
        isActive: false,
        isPttHeld: false,
        isReady: true,
        /** normalized volume of the microphone, from 0 to 1 */
        value: 0,
    });
    const isOpen = computed(
        () =>
            state.isActive &&
            (store.settings.usePushToTalk ? state.isPttHeld : state.isAboveThreshold)
    );
    // with push-to-talk nothing gets through until the key is held
    const level = computed(() =>
        store.settings.usePushToTalk && !state.isPttHeld ? 0 : state.value
    );
    const mutex = new Mutex();
    let audioEl;
    /** @type {{ hasDeafened: boolean, hasMuted: boolean, isApplied: boolean }|undefined} */
    let callChanges;
    let isUnmounted = false;
    let monitorPromise;
    let releaseTimeout;
    let stream;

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
        stream = await navigator.mediaDevices.getUserMedia({
            audio: store.settings.audioConstraints,
        });
        audioEl = new window.Audio();
        audioEl.muted = !isOpen();
        audioEl.srcObject = stream;
        await audioEl.setSinkId?.(store.settings.audioOutputDeviceId).catch(() => {});
        audioEl.play().catch(() => {});
        await startMonitor();
    }

    async function closeMicrophone() {
        await stopMonitor();
        closeStream(stream);
        stream = undefined;
        if (audioEl) {
            // a media element with a live srcObject is kept alive once detached
            audioEl.srcObject = null;
            audioEl.load();
            audioEl = undefined;
        }
    }

    async function muteCall() {
        const session = rtc.selfSession;
        if (!session) {
            return;
        }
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

    async function restoreCall() {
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

    async function stop({ restoreCallState = true } = {}) {
        clearTimeout(releaseTimeout);
        Object.assign(state, {
            isAboveThreshold: false,
            isActive: false,
            isPttHeld: false,
            value: 0,
        });
        await closeMicrophone();
        if (restoreCallState) {
            await restoreCall();
        }
        callChanges = undefined;
    }

    async function start() {
        try {
            await openMicrophone();
        } catch {
            await closeMicrophone();
            store.dialog.add(CallPermissionDeniedDialog, { permissionType: "microphone" });
            return;
        }
        if (isUnmounted) {
            await closeMicrophone();
            return;
        }
        await muteCall();
        state.isActive = true;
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
        clearTimeout(releaseTimeout);
        if (isHeld) {
            state.isPttHeld = true;
            return;
        }
        releaseTimeout = setTimeout(
            () => (state.isPttHeld = false),
            store.settings.voiceActiveDuration
        );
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
                try {
                    await openMicrophone();
                } catch {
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
                return;
            }
            if (session && isMuted && isDeaf) {
                // a call hosted by another tab is muted asynchronously
                callChanges.isApplied = true;
                return;
            }
            if (callChanges.isApplied || !session) {
                callChanges = undefined;
                mutex.exec(() => state.isActive && stop({ restoreCallState: false }));
            }
        },
        { initialRun: false }
    );
    onWillUnmount(() => {
        isUnmounted = true;
        mutex.exec(() => state.isActive && stop());
    });
    return { isOpen, level, setPttHeld, state, toggle };
}

/**
 * Plays a short sound once on the selected speakers.
 */
export function useSpeakerTest() {
    const store = useService("mail.store");
    const state = proxy({ isActive: false });
    let audio;

    function stop() {
        audio?.pause();
        audio = undefined;
        state.isActive = false;
    }

    async function play() {
        const testAudio = new window.Audio();
        audio = testAudio;
        state.isActive = true;
        const ext = testAudio.canPlayType("audio/ogg; codecs=vorbis") ? ".ogg" : ".mp3";
        testAudio.src = url(`/mail/static/src/audio/call-join${ext}`);
        testAudio.volume = 0.75;
        testAudio.addEventListener("ended", () => audio === testAudio && stop());
        await testAudio.setSinkId?.(store.settings.audioOutputDeviceId).catch(() => {});
        if (audio === testAudio) {
            testAudio.play().catch(() => audio === testAudio && stop());
        }
    }

    function toggle() {
        if (state.isActive) {
            stop();
        } else {
            play();
        }
    }

    onWillUnmount(stop);
    return { state, toggle };
}
