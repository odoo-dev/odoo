/** Mirrors a video track horizontally by drawing its frames flipped on a canvas. */
export class MirrorManager {
    canvas = document.createElement("canvas");
    context;
    frameRequestId;
    /** @type {MediaStreamTrack} the track to mirror */
    sourceTrack;
    /** @type {MediaStreamTrack} the mirrored track */
    track;
    video = document.createElement("video");
    worker;

    /** @param {MediaStreamTrack} sourceTrack */
    constructor(sourceTrack) {
        this.sourceTrack = sourceTrack;
        this.context = this.canvas.getContext("2d");
        this.track = this.canvas.captureStream().getVideoTracks()[0];
        this.video.srcObject = new MediaStream([sourceTrack]);
        Promise.resolve(this.video.play()).catch(() => {});
        try {
            this.worker = new Worker("/mail/static/src/discuss/call/common/tick_worker.js");
        } catch {
            this._requestAnimationFrame();
            return;
        }
        this.worker.onmessage = () => {
            this._drawFrame();
            this.worker.postMessage({ command: "tock" });
        };
        this.worker.onerror = () => {
            this.worker.terminate();
            this.worker = undefined;
            this._requestAnimationFrame();
        };
        this.worker.postMessage({ command: "start" });
    }

    close() {
        if (this.worker) {
            this.worker.postMessage({ command: "stop" });
            this.worker.terminate();
        } else {
            cancelAnimationFrame(this.frameRequestId);
        }
        this.video.srcObject = null;
        this.track.stop();
    }

    _drawFrame() {
        const { videoHeight, videoWidth } = this.video;
        if (!videoWidth || !videoHeight) {
            return;
        }
        if (this.canvas.width !== videoWidth || this.canvas.height !== videoHeight) {
            this.canvas.width = videoWidth;
            this.canvas.height = videoHeight;
        }
        this.context.setTransform(-1, 0, 0, 1, videoWidth, 0);
        this.context.drawImage(this.video, 0, 0, videoWidth, videoHeight);
    }

    _requestAnimationFrame() {
        this.frameRequestId = requestAnimationFrame(() => {
            this._drawFrame();
            this._requestAnimationFrame();
        });
    }
}
