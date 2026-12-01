import {
    Component,
    onWillUnmount,
    signal,
    t,
    useListener,
    usePlugin,
    useProps,
    xml,
} from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { isMobileOS } from "@web/core/browser/feature_detection";
import { useService } from "@web/core/utils/hooks";
import { Tabs, Tab } from "@mail/core/common/tabs";
import { useMicrophoneVolume } from "@mail/utils/common/hooks";
import { ActionPanel } from "@mail/discuss/core/common/action_panel";
import { CameraPreview } from "@mail/discuss/call/common/camera_preview";
import { DeviceSelect } from "@mail/discuss/call/common/device_select";
import { Dialog } from "@web/core/dialog/dialog";
import { DebugModePlugin } from "@web/core/debug_mode_plugin";
import { PttExtensionPlugin } from "@mail/discuss/call/common/ptt_extension_plugin";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";

export class CallSettings extends Component {
    static template = "discuss.CallSettings";
    static components = { ActionPanel, CameraPreview, DeviceSelect, Tabs, Tab };

    debugMode = usePlugin(DebugModePlugin);

    setup() {
        super.setup();
        this.props = useProps({
            close: t.function([t.instanceOf(MouseEvent)]).optional(),
            initialTab: t.string().optional(),
            isCompact: t.boolean().optional(),
            withActionPanel: t.boolean().optional(true),
        });
        this.notification = usePlugin(NotificationPlugin);
        this.showCameraPreview = signal(false);
        this.store = useService("mail.store");
        this.rtc = useService("discuss.rtc");
        this.microphoneVolume = useMicrophoneVolume({ playback: true });
        this.pttExtService = usePlugin(PttExtensionPlugin);
        useListener(window, "keydown", (ev) => this._onKeyDown(ev), { capture: true });
        useListener(window, "keyup", (ev) => this._onKeyUp(ev), { capture: true });
        onWillUnmount(() => (this.store.settings.isRegisteringKey = false));
        onWillUnmount(() => this.restoreCallAfterAudioTest());
        this.isMobileOS = isMobileOS;
    }

    /**
     * What the audio test changed in the ongoing call, to undo it once the test stops.
     */
    audioTestCallChanges = { muted: false, deafened: false };

    get audioTestTooltip() {
        return this.rtc.selfSession
            ? _t("You'll be muted and deafened in the call during the audio test.")
            : "";
    }

    get stopText() {
        return _t("Stop test");
    }

    get testText() {
        return _t("Test audio");
    }

    async onClickTestAudio() {
        if (this.microphoneVolume.isActive) {
            await this.microphoneVolume.toggle();
            await this.restoreCallAfterAudioTest();
            return;
        }
        // before playing back, so that the call and the test do not hear each other
        await this.silenceCallForAudioTest();
        await this.microphoneVolume.toggle();
        if (!this.microphoneVolume.isActive) {
            // e.g. the microphone permission was denied
            await this.restoreCallAfterAudioTest();
        }
    }

    async silenceCallForAudioTest() {
        const session = this.rtc.selfSession;
        if (!session) {
            return;
        }
        if (!session.is_muted) {
            this.audioTestCallChanges.muted = true;
            await this.rtc.mute();
        }
        if (!session.is_deaf) {
            this.audioTestCallChanges.deafened = true;
            await this.rtc.deafen();
        }
    }

    async restoreCallAfterAudioTest() {
        const { muted, deafened } = this.audioTestCallChanges;
        this.audioTestCallChanges = { muted: false, deafened: false };
        const session = this.rtc.selfSession;
        if (!session) {
            return;
        }
        // only undo what the test did: keep what the user changed during the test
        if (deafened && session.is_deaf) {
            await this.rtc.undeafen();
        }
        if (muted && session.is_muted) {
            await this.rtc.unmute();
        }
    }

    _onKeyDown(ev) {
        if (!this.store.settings.isRegisteringKey) {
            return;
        }
        ev.stopPropagation();
        ev.preventDefault();
        this.store.settings.setPushToTalkKey(ev);
    }

    _onKeyUp(ev) {
        if (!this.store.settings.isRegisteringKey) {
            return;
        }
        ev.stopPropagation();
        ev.preventDefault();
        this.store.settings.isRegisteringKey = false;
    }

    onChangeLogRtc(ev) {
        this.store.settings.logRtc = ev.target.checked;
    }

    onClickDownloadLogs() {
        this.rtc.dumpLogs({ download: true });
    }

    onClickRegisterKeyButton() {
        this.store.settings.isRegisteringKey = !this.store.settings.isRegisteringKey;
    }

    onChangeDelay(ev) {
        this.store.settings.setDelayValue(ev.target.value);
    }

    onChangeBlur(ev) {
        this.store.settings.useBlur = ev.target.checked;
    }

    onChangeCallAutoFocus() {
        this.store.settings.useCallAutoFocus = !this.store.settings.useCallAutoFocus;
    }

    onChangePushToTalk(ev) {
        this.store.settings.usePushToTalk = ev.target.checked;
    }

    onChangeShowCameraPreview(ev) {
        this.showCameraPreview.set(ev.target.checked);
    }

    onCameraStateChange(isCameraActive) {
        if (!isCameraActive) {
            this.showCameraPreview.set(false);
            this.notification.add(
                _t("Couldn't show the camera preview. Check that your camera is available."),
                { type: "warning" }
            );
        }
    }

    onInputBackgroundBlurAmount(ev) {
        this.store.settings.backgroundBlurAmount = Number(ev.target.value);
    }

    onInputEdgeBlurAmount(ev) {
        this.store.settings.edgeBlurAmount = Number(ev.target.value);
    }
}

export class CallSettingsDialog extends Component {
    static template = xml`
        <Dialog size="'md'" footer="false" title.translate="Voice &amp; Video Settings">
            <CallSettings initialTab="this.props.initialTab" withActionPanel="false"/>
        </Dialog>
    `;
    props = useProps({ initialTab: t.string().optional() });
    static components = { CallSettings, Dialog };
}
