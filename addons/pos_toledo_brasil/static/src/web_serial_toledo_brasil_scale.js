import { _t } from "@web/core/l10n/translation";
import { delay } from "@web/core/utils/concurrency";
import { WEB_SERIAL_SCALES, WebSerialScale } from "@iot_webserial/web_serial_scale";

/**
 * Toledo do Brasil 8217 (protocol P05A) and Prix 3 Fit (protocol Prt3) scales.
 * Both protocols are identical on the wire: the ENQ character is sent and the
 * scale replies with either the stable weight in grams or a status.
 */

const ENQ = "\x05";
const ETX = "\x03";

// eslint-disable-next-line no-control-regex
const WEIGHT_REGEX = /\x02(\d{5})\x03/;
// eslint-disable-next-line no-control-regex
const STATUS_REGEX = /\x02([INS])\1{4}\x03/;
// eslint-disable-next-line no-control-regex
const SUPPORTED_REGEX = /^\x02(?:\d{5}|([INS])\1{4})\x03$/;

const STATUS_CODES = {
    I: "SCALE_IN_MOTION",
    N: "UNDER_ZERO",
    S: "OVER_CAPACITY",
};

export class WebSerialToledoBrasilScale extends WebSerialScale {
    constructor() {
        super(...arguments);
        // This protocol has no net weight flag, so the tare mode cannot be detected
        this.tareEnabled = false;
    }

    /** @returns {import("@iot_webserial/web_serial_device").SerialPortOptions} */
    get serialPortOptions() {
        return { baudRate: 9600, dataBits: 8, stopBits: 1, parity: "none" };
    }

    async supported() {
        // These scales have no echo command: send the weight request and
        // check that the reply has the exact format of this protocol.
        await this.write(ENQ);
        const response = await this.readUntil(ETX);
        return SUPPORTED_REGEX.test(response);
    }

    /** @returns {Promise<number | null>} the new weight or null if it didn't change */
    async readWeight() {
        await this.write(ENQ);
        const response = await this.readUntil(ETX);
        if (!response) {
            throw new Error(_t("The scale did not respond"));
        }

        const weightMatch = response.match(WEIGHT_REGEX);
        if (weightMatch) {
            this.updateStatus(null);
            return parseInt(weightMatch[1], 10) / 1000;
        }

        const statusMatch = response.match(STATUS_REGEX);
        if (statusMatch) {
            this.updateStatus(statusMatch[1]);
            if (this.status.SCALE_IN_MOTION) {
                // If the scale is in motion, we wait and try to read again
                await delay(100);
                return this.readWeight();
            }
        }

        return null;
    }

    /** @param {"I" | "N" | "S" | null} statusCode */
    updateStatus(statusCode) {
        for (const status in this.status) {
            this.status[status] = false;
        }
        if (statusCode) {
            this.status[STATUS_CODES[statusCode]] = true;
        }
    }
}

// Insert right after the Mettler-Toledo scale so that this scale is probed
// before any scale whose `supported` method accepts every serial device.
const mettlerToledoIndex = WEB_SERIAL_SCALES.indexOf(WebSerialScale);
WEB_SERIAL_SCALES.splice(mettlerToledoIndex + 1, 0, WebSerialToledoBrasilScale);
