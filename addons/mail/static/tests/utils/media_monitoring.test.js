import { monitorAudio } from "@mail/utils/common/media_monitoring";
import { describe, expect, test } from "@odoo/hoot";
import { patchWithCleanup } from "@web/../tests/web_test_helpers";

describe.current.tags("headless");

test("the audio context is closed once its processor has stopped", async () => {
    let node;
    patchWithCleanup(window, {
        AudioContext: class {
            audioWorklet = { async addModule() {} };
            state = "running";
            async close() {
                expect.step("close");
            }
            createMediaStreamSource() {
                return { connect() {}, disconnect() {} };
            }
            async resume() {}
        },
        AudioWorkletNode: class {
            constructor(context) {
                this.context = context;
                this.port = { postMessage: (message) => expect.step(message) };
                node = this;
            }
            disconnect() {
                expect.step("disconnect");
            }
        },
        MediaStream: class {},
    });
    const disconnect = await monitorAudio({ clone: () => ({ stop() {} }) });
    const closed = disconnect();
    node.port.onmessage({ data: { volume: 0 } });
    await Promise.resolve();
    expect.verifySteps(["stop"]);
    node.port.onmessage({ data: "stopped" });
    await closed;
    expect.verifySteps(["disconnect", "close"]);
    expect(node.port.onmessage).toBe(null);
});
