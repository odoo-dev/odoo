import { advanceTime, describe, expect, test, tick } from "@odoo/hoot";
import { FakeSerialPort } from "@iot_webserial/../tests/fake_serial_port";
import { WEB_SERIAL_SCALES, WebSerialScale } from "@iot_webserial/web_serial_scale";
import { WebSerialToledoBrasilScale } from "@pos_toledo_brasil/web_serial_toledo_brasil_scale";
import { patchTranslations } from "@web/../tests/web_test_helpers";

describe.current.tags("headless");

const openScale = async () => {
    const port = new FakeSerialPort();
    const scale = new WebSerialToledoBrasilScale(port);
    const openPromise = scale.open();
    await port.simulateResponse("\x0200000\x03");
    await expect(openPromise).resolves.toBe(true);
    port.writeBuffer = "";
    return { port, scale };
};

test("is probed right after the Mettler-Toledo scale", () => {
    expect(WEB_SERIAL_SCALES.indexOf(WebSerialToledoBrasilScale)).toBe(
        WEB_SERIAL_SCALES.indexOf(WebSerialScale) + 1
    );
});

test("opens scale if a weight response is received", async () => {
    const port = new FakeSerialPort();
    const scale = new WebSerialToledoBrasilScale(port);

    const openPromise = scale.open();

    await port.expectWrite("\x05");
    await port.simulateResponse("\x0201234\x03");
    await expect(openPromise).resolves.toBe(true);
    expect(port.options).toEqual({ baudRate: 9600, dataBits: 8, stopBits: 1, parity: "none" });
});

test("opens scale if a status response is received", async () => {
    const port = new FakeSerialPort();
    const scale = new WebSerialToledoBrasilScale(port);

    const openPromise = scale.open();

    await port.expectWrite("\x05");
    await port.simulateResponse("\x02IIIII\x03");
    await expect(openPromise).resolves.toBe(true);
});

test("does not open scale if bad response is received", async () => {
    const port = new FakeSerialPort();
    const scale = new WebSerialToledoBrasilScale(port);

    const openPromise = scale.open();

    await port.expectWrite("\x05");
    await port.simulateResponse("\x02IINSS\x03");
    await expect(openPromise).resolves.toBe(false);
    expect(port.isOpen).toBe(false);
});

test("does not open scale if a Mettler-Toledo response is received", async () => {
    const port = new FakeSerialPort();
    const scale = new WebSerialToledoBrasilScale(port);

    const openPromise = scale.open();

    await port.expectWrite("\x05");
    await port.simulateResponse("\x0201.234\r");
    await tick();
    await advanceTime(1000);
    await expect(openPromise).resolves.toBe(false);
    expect(port.isOpen).toBe(false);
});

test("does not open scale if nothing is received", async () => {
    const port = new FakeSerialPort();
    const scale = new WebSerialToledoBrasilScale(port);

    const openPromise = scale.open();

    await port.expectWrite("\x05");
    await tick();
    await advanceTime(1000);
    await expect(openPromise).resolves.toBe(false);
    expect(port.isOpen).toBe(false);
});

test("reads weight in kilograms", async () => {
    const { port, scale } = await openScale();

    const weightPromise = scale.readWeight();

    await port.expectWrite("\x05");
    await port.simulateResponse("\x0214385\x03");
    await expect(weightPromise).resolves.toBe(14.385);
    expect(scale.tareEnabled).toBe(false);
    expect(Object.values(scale.status).some(Boolean)).toBe(false);
});

test("retries reading if the scale is in motion", async () => {
    const { port, scale } = await openScale();

    const weightPromise = scale.readWeight();

    await port.expectWrite("\x05");
    await port.simulateResponse("\x02IIIII\x03");
    expect(scale.status.SCALE_IN_MOTION).toBe(true);
    await advanceTime(100);
    await port.expectWrite("\x05");
    await port.simulateResponse("\x0201234\x03");
    await expect(weightPromise).resolves.toBe(1.234);
    expect(scale.status.SCALE_IN_MOTION).toBe(false);
});

test("returns null and sets status when under zero", async () => {
    const { port, scale } = await openScale();

    const weightPromise = scale.readWeight();

    await port.expectWrite("\x05");
    await port.simulateResponse("\x02NNNNN\x03");
    await expect(weightPromise).resolves.toBe(null);
    expect(scale.status.UNDER_ZERO).toBe(true);
    expect(scale.status.OVER_CAPACITY).toBe(false);
});

test("returns null and sets status when over capacity", async () => {
    const { port, scale } = await openScale();

    const weightPromise = scale.readWeight();

    await port.expectWrite("\x05");
    await port.simulateResponse("\x02SSSSS\x03");
    await expect(weightPromise).resolves.toBe(null);
    expect(scale.status.OVER_CAPACITY).toBe(true);
    expect(scale.status.UNDER_ZERO).toBe(false);
});

test("clears the error status once a weight is received", async () => {
    const { port, scale } = await openScale();

    let weightPromise = scale.readWeight();
    await port.expectWrite("\x05");
    await port.simulateResponse("\x02SSSSS\x03");
    await expect(weightPromise).resolves.toBe(null);

    weightPromise = scale.readWeight();
    await port.expectWrite("\x05");
    await port.simulateResponse("\x0200500\x03");
    await expect(weightPromise).resolves.toBe(0.5);
    expect(scale.status.OVER_CAPACITY).toBe(false);
});

test("throws when the scale does not respond", async () => {
    patchTranslations();
    const { port, scale } = await openScale();

    const errorPromise = scale.readWeight().catch((error) => error.message);

    await port.expectWrite("\x05");
    await tick();
    await advanceTime(1000);
    await expect(errorPromise).resolves.toBe("The scale did not respond");
});
