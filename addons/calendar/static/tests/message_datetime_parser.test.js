import { findDatetimes } from "@calendar/core/web/message_datetime/message_datetime_parser";
import { expect, test } from "@odoo/hoot";

const { DateTime } = luxon;
// a Thursday morning
const ANCHOR = DateTime.fromISO("2026-11-26T10:00", { zone: "Europe/Brussels" });
// an event title, read on the day of the event
const TITLE = { anchor: ANCHOR.startOf("day"), title: true };

for (const [text, expected, options] of [
    // unmarked hours are business hours; a time already past is the next one
    ["4:30", "2026-11-26 16:30"],
    ["6:00", "2026-11-26 18:00"],
    ["7:00", "2026-11-27 07:00"],
    ["12:00", "2026-11-26 12:00"],
    ["04:30", "2026-11-27 04:30"],
    ["4h30", "2026-11-27 04:30"],
    ["16:30", "2026-11-26 16:30"],
    ["4am", "2026-11-27 04:00"],
    ["12am", "2026-11-27 00:00"],
    ["12pm", "2026-11-26 12:00"],
    // a time alone needs a clock
    ["8", null],
    ["4 Uhr", null],
    ["version 4.30", null],
    ["score 3:0", null],
    // any short word joins a day and its time, in the given locales
    ["Friday 4pm", "2026-11-27 16:00"],
    ["Fri 4pm", "2026-11-27 16:00"],
    ["Friday at 4:30pm", "2026-11-27 16:30"],
    ["Friday 15.00", "2026-11-27 15:00"],
    ["Friday around 4:30pm", "2026-11-27 16:30"],
    ["vendredi à 16h30", "2026-11-27 16:30", { locale: "fr-FR" }],
    ["Freitag um 16:30 Uhr", "Freitag um 16:30: 2026-11-27 16:30", { locale: "de-DE" }],
    ["vrijdag om 16:30", "2026-11-27 16:30", { locale: "nl-NL" }],
    ["viernes a las 16:30", "2026-11-27 16:30", { locale: "es-ES" }],
    // a language not given: the time only
    ["vendredi 16:30", "16:30: 2026-11-26 16:30"],
    ["Friday 25:00", "Friday: 2026-11-27"],
    // a short day needs its time: "sat" is also a word
    ["I sat down", null],
    ["I sat at 5pm", "5pm: 2026-11-26 17:00"],
    // ranges are the shortest meeting in business hours, and may end overnight
    ["Friday 8 to 11", "2026-11-27 08:00 - 2026-11-27 11:00"],
    ["vendredi de 8 à 11", "2026-11-27 08:00 - 2026-11-27 11:00", { locale: "fr-FR" }],
    ["Friday 8AM to 11AM", "2026-11-27 08:00 - 2026-11-27 11:00"],
    ["Friday 5 to 10", "2026-11-27 05:00 - 2026-11-27 10:00"],
    ["5pm to 10", "2026-11-26 17:00 - 2026-11-26 22:00"],
    ["4-5pm", "2026-11-26 16:00 - 2026-11-26 17:00"],
    ["11-1pm", "2026-11-26 11:00 - 2026-11-26 13:00"],
    ["11pm-1am", "2026-11-26 23:00 - 2026-11-27 01:00"],
    ["16:00-1:00", "2026-11-26 16:00 - 2026-11-27 01:00"],
    ["4h30-5pm", "2026-11-27 04:30 - 2026-11-27 17:00"],
    // bare hours are not a range without a day
    ["8-11", null],
    ["8 to 11", null],
    ["we are 8 to 11 people", null],
    ["le 12 à 16h", null, { locale: "fr-FR" }],
    ["4 not 5pm", null],
    // days
    ["tomorrow 4pm", "2026-11-27 16:00"],
    ["demain à 14h", "2026-11-27 14:00", { locale: "fr-FR" }],
    ["Monday", "2026-11-30"],
    ["Nov 28", "2026-11-28"],
    ["Jan 5 at 9:30", "2027-01-05 09:30"],
    ["28 novembre à 10h", "2026-11-28 10:00", { locale: "fr-FR" }],
    ["28 декабря в 15:00", "2026-12-28 15:00", { locale: "ru-RU" }],
    ["Nov 31", null],
    // two days joined by a dash or a word are a range, not by "and" nor "or"
    ["Monday to Wednesday", "2026-11-30 - 2026-12-02"],
    ["Monday - Wednesday", "2026-11-30 - 2026-12-02"],
    ["lundi au mercredi", "2026-11-30 - 2026-12-02", { locale: "fr-FR" }],
    ["Montag bis Mittwoch", "2026-11-30 - 2026-12-02", { locale: "de-DE" }],
    ["Nov 28 to Dec 2", "2026-11-28 - 2026-12-02"],
    ["Monday and Wednesday", ["Monday: 2026-11-30", "Wednesday: 2026-12-02"]],
    ["lundi ou mercredi", ["lundi: 2026-11-30", "mercredi: 2026-12-02"], { locale: "fr-FR" }],
    ["I'm off Dec 23 to Dec 27", "Dec 23 to Dec 27: 2026-12-23 - 2026-12-27"],
    ["Monday 9am to Wednesday 5pm", "2026-11-30 09:00 - 2026-12-02 17:00"],
    // as written in emails and invitations
    ["Thursday, December 17 at 2:00 PM", "2026-12-17 14:00"],
    ["Thu, Dec 17, 2026 2:00 PM - 3:00 PM", "2026-12-17 14:00 - 2026-12-17 15:00"],
    ["17 December 2026 at 14:00", "2026-12-17 14:00"],
    ["between 2 and 4pm", "2 and 4pm: 2026-11-26 14:00 - 2026-11-26 16:00"],
    ["Friday between 2 and 4pm", "2026-11-27 14:00 - 2026-11-27 16:00"],
    ["4pm or 5pm", ["4pm: 2026-11-26 16:00", "5pm: 2026-11-26 17:00"]],
    ["3pm on Friday", "2026-11-27 15:00"],
    ["2:30pm today", "2026-11-26 14:30"],
    ["on the 15th at 3pm", null],
    // "Nov 26-28" is not read
    ["Nov 26-28", null],
    ["Nov 26-28 at 4pm", null],
    // numeric dates follow the date format and need a time or a year
    ["11.12.2026 at 9pm", "2026-12-11 21:00", { dateFormat: "dd.MM.yyyy" }],
    ["13.04.2027 4pm", "2027-04-13 16:00", { dateFormat: "dd.MM.yyyy" }],
    ["03/04/2027 4pm", "2027-04-03 16:00", { dateFormat: "dd/MM/yyyy" }],
    ["13/04/2027 4pm", "2027-04-13 16:00", { dateFormat: "dd/MM/yyyy" }],
    ["03/04/2027 4pm", "2027-03-04 16:00"],
    ["04/13/2027 4pm", "2027-04-13 16:00"],
    ["03/04 4pm", "2027-03-04 16:00"],
    ["11/28/2026", "2026-11-28"],
    ["11/28", null],
    ["24/7", null],
    ["the 28th", null],
    ["02/30/2027 4pm", null],
    // a time after a number is on a date not read here
    ["2027-02-30 9am", null],
    // in a title, bare hours are a time range
    ["9am meeting", "9am: 2026-11-26 09:00", TITLE],
    ["9h coffee break", "9h: 2026-11-26 09:00", TITLE],
    ["9H standup", "9H: 2026-11-26 09:00", TITLE],
    ["9:00 presentation", "9:00: 2026-11-26 09:00", TITLE],
    ["09:00 call", "09:00: 2026-11-26 09:00", TITLE],
    ["9 pm sync", "9 pm: 2026-11-26 21:00", TITLE],
    ["21h dinner", "21h: 2026-11-26 21:00", TITLE],
    ["21:30 evening call", "21:30: 2026-11-26 21:30", TITLE],
    ["2pm review", "2pm: 2026-11-26 14:00", TITLE],
    ["14:30 meeting", "14:30: 2026-11-26 14:30", TITLE],
    ["9:30pm sync", "9:30pm: 2026-11-26 21:30", TITLE],
    ["sync 9:30", "9:30: 2026-11-26 09:30", TITLE],
    ["9-10 workshop", "9-10: 2026-11-26 09:00 - 2026-11-26 10:00", TITLE],
    ["9 to 10 workshop", "9 to 10: 2026-11-26 09:00 - 2026-11-26 10:00", TITLE],
    ["9–11h training", "9–11h: 2026-11-26 09:00 - 2026-11-26 11:00", TITLE],
    ["2pm-4pm meeting", "2pm-4pm: 2026-11-26 14:00 - 2026-11-26 16:00", TITLE],
    ["14:30-16:00 review", "14:30-16:00: 2026-11-26 14:30 - 2026-11-26 16:00", TITLE],
    ["9:00-10:30 session", "9:00-10:30: 2026-11-26 09:00 - 2026-11-26 10:30", TITLE],
    ["10h-12h break", "10h-12h: 2026-11-26 10:00 - 2026-11-26 12:00", TITLE],
    ["11 pm to 1 am lan party", "11 pm to 1 am: 2026-11-26 23:00 - 2026-11-27 01:00", TITLE],
    ["9 to 5 worktime", "9 to 5: 2026-11-26 09:00 - 2026-11-26 17:00", TITLE],
    ["9am-11 workshop", "9am-11: 2026-11-26 09:00 - 2026-11-26 11:00", TITLE],
    ["9-11am workshop", "9-11am: 2026-11-26 09:00 - 2026-11-26 11:00", TITLE],
    ["9am–11h training", "9am–11h: 2026-11-26 09:00 - 2026-11-26 11:00", TITLE],
    ["9–11 pm shift", "9–11 pm: 2026-11-26 21:00 - 2026-11-26 23:00", TITLE],
    ["9:30-11 meeting", "9:30-11: 2026-11-26 09:30 - 2026-11-26 11:00", TITLE],
    ["9-11:30 meeting", "9-11:30: 2026-11-26 09:00 - 2026-11-26 11:30", TITLE],
    ["Meeting 9-10", "9-10: 2026-11-26 09:00 - 2026-11-26 10:00", TITLE],
    // a title without a time
    ["Project meeting", null, TITLE],
    ["Standup", null, TITLE],
    ["Quick sync", null, TITLE],
    ["Review session", null, TITLE],
    ["Version 2.10 release", null, TITLE],
    ["RFC 3339 discussion", null, TITLE],
    ["Budget 2024 review", null, TITLE],
    ["Top 10 priorities", null, TITLE],
    ["25h maintenance", null, TITLE],
    ["9:99 meeting", null, TITLE],
    ["32:00 review", null, TITLE],
    ["meeting at nine", null, TITLE],
    ["room 9 booking", null, TITLE],
    ["phase 2 planning", null, TITLE],
    ["test 19-3-2026", null, TITLE],
    ["9-11-12 meeting", null, TITLE],
    ["9- meeting", null, TITLE],
    ["-11 training", null, TITLE],
    ["9--11 workshop", null, TITLE],
    ["foo10am", null, TITLE],
    ["meeting10-11", null, TITLE],
    // relative days follow the anchor's zone across midnight
    [
        "tomorrow 4pm",
        "2026-11-27 16:00",
        {
            anchor: DateTime.fromISO("2026-11-26T23:30Z").setZone("America/New_York"),
        },
    ],
]) {
    const { locale = "en-US", dateFormat = "MM/dd/yyyy", anchor = ANCHOR, title } = options ?? {};
    test(`${text} (${locale}, ${dateFormat}, ${anchor.zoneName}${title ? ", title" : ""})`, () => {
        const locales = [locale, "en"];
        const actual = findDatetimes(text, { anchor, locales, dateFormat, title }).map(
            ({ index, length, start, stop, allDay }) => {
                const format = allDay ? "yyyy-MM-dd" : "yyyy-MM-dd HH:mm";
                const dates = [start, stop]
                    .filter(Boolean)
                    .map((date) => date.toFormat(format))
                    .join(" - ");
                const slotText = text.slice(index, index + length);
                return slotText === text ? dates : `${slotText}: ${dates}`;
            }
        );
        expect(actual).toEqual(expected ? [expected].flat() : []);
    });
}
