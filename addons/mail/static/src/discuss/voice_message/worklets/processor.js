class AudioProcessor extends AudioWorkletProcessor {
    constructor(options) {
        super();
        this.port.onmessage = () => (this.isStopping = true);
    }
    process(allInputs) {
        if (this.isStopping) {
            this.port.postMessage("stopped");
            return false;
        }
        const inputs = allInputs[0][0];
        this.port.postMessage(inputs);
        return true;
    }
}
registerProcessor("processor", AudioProcessor);
