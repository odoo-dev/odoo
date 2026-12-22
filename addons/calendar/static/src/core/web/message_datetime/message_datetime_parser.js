/**
 * Finds meetings in a text: a day, a time, or both.
 * - days: "today", "tomorrow", "Friday", "Fri 4pm", "Nov 28", "28 novembre", "28/11 at 2pm"
 * - times: "4pm", "16:30", "16h", "15.00", ranges "8AM to 11", "4-5pm"
 * Not "8-11" alone, nor "24/7".
 *
 * Names come from the browser in the given locales and any short word may join the parts
 * ("at", "de", "à", "kl.", "um"), so nothing is translated here.
 */

const { DateTime, Info } = luxon;

const LETTER = String.raw`[\p{L}\p{M}\p{N}]`;
const BEFORE = String.raw`(?<!${LETTER})`;
/** Not glued to a letter, a digit or a date: "Friday" but not "Fridays", "16" but not "16.11". */
const END = String.raw`(?!${LETTER}|[.:/]\d)`;
const grammars = new Map();

function normalize(name) {
    return name
        .toLowerCase()
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .replace(/\.$/, "");
}

/** The names as a regex, as written and without accents ("miércoles", "miercoles"). */
function alternation(names) {
    const forms = new Set();
    for (const name of names) {
        forms.add(name.toLowerCase().replace(/\.$/, "")).add(normalize(name));
    }
    return [...forms]
        .filter(Boolean)
        .sort((a, b) => b.length - a.length)
        .map((form) => form.replace(/[\\^$.*+?()[\]{}|/]/g, "\\$&"))
        .join("|");
}

/** Two letter names are words too ("do", "ma"), except relative days ("कल"). */
function keepNames(names) {
    const lookup = new Map();
    for (const [name, value] of names) {
        const key = normalize(name);
        if (key.length >= 3) {
            lookup.set(key, value);
        } else if (value.offset !== undefined) {
            lookup.set(key, { ...value, short: true });
        }
    }
    const kept = [...names.keys()].filter((name) => lookup.has(normalize(name)));
    return { lookup, pattern: alternation(kept) };
}

function buildGrammar(locales, dateFormat) {
    const days = new Map();
    const months = new Map();
    // "AM" and "PM" come with "en"
    const meridiems = new Map([
        ["a.m.", "am"],
        ["p.m.", "pm"],
    ]);
    // "and", "or": two days, not a range of days; "or": two times, not a range of times
    const lists = new Set();
    const ors = new Set();
    for (const locale of locales) {
        try {
            const relative = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
            [0, 1].forEach((offset) => days.set(relative.format(offset, "day"), { offset }));
            for (const short of [true, false]) {
                const length = short ? "short" : "long";
                Info.weekdays(length, { locale }).forEach((name, i) =>
                    days.set(name, { weekday: i + 1, short })
                );
                for (const list of ["months", "monthsFormat"]) {
                    Info[list](length, { locale }).forEach((name, i) =>
                        months.set(name, { month: i + 1 })
                    );
                }
            }
            Info.meridiems({ locale }).forEach((name, i) =>
                meridiems.set(name.toLowerCase(), i ? "pm" : "am")
            );
            for (const type of ["conjunction", "disjunction"]) {
                const list = new Intl.ListFormat(locale, { type }).format(["a", "b"]);
                const joiner = list.slice(1, -1).trim().toLowerCase();
                lists.add(joiner);
                if (type === "disjunction") {
                    ors.add(joiner);
                }
            }
        } catch {
            // a locale unknown to the browser has no names
        }
    }
    const dayNames = keepNames(days);
    const monthNames = keepNames(months);
    const meridiem = alternation(meridiems.keys());
    // any short word: "at", "kl.", "um", "को"
    const word = String.raw`[\p{L}\p{M}]{1,6}\.?\s+`;
    const gap = String.raw`(?:[\s.,()]*(?:${word}){0,2}|\s?@\s?)`;
    const range = String.raw`(?:\s*[-\u2013~]\s*|\s*(?!(?:${alternation(ors)})\s)(?:${word}){1,2})`;
    const time = (n) =>
        String.raw`(?<value${n}>(?<hour${n}>\d{1,2})` +
        String.raw`(?:(?::|\.(?=\d{2}(?!\.))|\s?h\s?)(?<minute${n}>\d{2}))?` +
        String.raw`(?:\s?(?<meridiem${n}>${meridiem}))?h?)${END}`;
    // numeric dates in the order of the user's date format: "28/11" or "11/28"
    const [first, second] = /d.*M/.test(dateFormat) ? ["d", "m"] : ["m", "d"];
    const month = (n) => String.raw`(?<!\d)(?<month${n}>${monthNames.pattern})\.?`;
    // as in invitations: "Thursday, December 17, 2026", "Thu 17 Dec 2026"
    const weekday = String.raw`(?:(?:${dayNames.pattern})\.?,?\s+)?`;
    const year = (n) => String.raw`(?:,?\s(?<y${n}>20\d{2}))?`;
    const day = [
        String.raw`${weekday}(?<d1>\d{1,2})\p{L}{0,2}\.?\s*(?:\p{L}{1,2}\s+)?${month(1)}${year(1)}`,
        String.raw`${weekday}${month(2)}\s*(?<d2>\d{1,2})\p{L}{0,2}${year(2)}`,
        String.raw`(?<${first}>\d{1,2})[/.](?<${second}>\d{1,2})(?:[/.](?<y>\d{4}))?`,
        String.raw`(?<name>${dayNames.pattern})\.?`,
    ].join("|");
    const regex = new RegExp(
        String.raw`${BEFORE}(?=[\p{L}\p{N}])(?:(?<day>${day})${END}(?:${gap})?)?` +
            String.raw`(?<time>${time(0)}(?:${range}${time(1)})?)?`,
        "giu"
    );
    return { regex, meridiems, lists, days: dayNames.lookup, months: monthNames.lookup };
}

/**
 * @param {string} text
 * @param {Object} options
 * @param {DateTime} options.anchor when the text was written
 * @param {string[]} options.locales locales of the names of days and months
 * @param {string} options.dateFormat luxon format giving the order of numeric dates
 * @param {boolean} [options.title] in a title, bare hours are a time range: "9-10 workshop"
 * @returns {{ index, length, start: DateTime, stop?: DateTime, allDay: boolean }[]} the slots
 */
export function findDatetimes(text, { anchor, locales, dateFormat, title = false }) {
    const key = `${locales}|${dateFormat}`;
    if (!grammars.has(key)) {
        grammars.set(key, buildGrammar(locales, dateFormat));
    }
    const grammar = grammars.get(key);
    const { regex } = grammar;
    const slots = [];
    regex.lastIndex = 0;
    let found;
    while ((found = regex.exec(text))) {
        const { 0: match, index, groups } = found;
        if (!match) {
            regex.lastIndex++;
            continue;
        }
        const second = groups.value1 ? match.lastIndexOf(groups.value1) : 0;
        const joiner = match.slice(groups.value0?.length, second);
        // a word joins bare hours after a day only: "Friday 8 to 11", not "le 12 à 16h"
        // but "and" does: "between 2 and 4pm"
        const isAnd = grammar.lists.has(joiner.trim().toLowerCase());
        const isBare = !groups.day && !title && !isMarked(groups, 0);
        if (second && isBare && /\p{L}/u.test(joiner) && !isAnd) {
            regex.lastIndex = index + second;
            continue;
        }
        let day = groups.day && readDay(groups, grammar);
        let time = parseTimes(groups, grammar.meridiems);
        const timeIndex = groups.time ? match.lastIndexOf(groups.time) : match.length;
        // a short day needs its time right after it: "Fri 4pm", but "I sat at 5pm" is a time
        if (day?.short && /\p{L}/u.test(match.slice(groups.day.length, timeIndex))) {
            day = undefined;
        }
        if (day?.date && !time?.marked) {
            time = null; // "Nov 5 to 10" is a range of days, not 10:00
            regex.lastIndex = index + groups.day.length; // "Nov 28 to Dec 2" reads "Dec 2"
        }
        const from = index + (day || !groups.day ? 0 : timeIndex);
        const before = text.slice(0, from);
        const number = /(?<![\d:])\d+(\p{L}{0,2})[-\s,.]*(?:[\p{L}\p{M}]{1,6}\s+)?$/u.exec(before);
        if (
            // a time alone needs a clock: "8AM", "14:00", "14h", not "8-11"
            (!day && !time?.marked && !(title && time?.stop)) ||
            // a time after a number is on a date not read here: "Nov 26-28 at 4pm", "the 15th"
            (!day && number && !grammar.meridiems.has(number[1].toLowerCase())) ||
            // a short day needs a time: "Sat 5pm", not "sat down"
            (day?.short && !time) ||
            // a numeric date needs a time or a year: "28/11 at 2pm", not "24/7"
            (day?.numeric && !day.year && !time) ||
            // part of a longer run of numbers: "Nov 26-28", "19-3-2026"
            /^[-\u2013~]\d/.test(text.slice(index + match.length))
        ) {
            continue;
        }
        const start = resolveStart(day, time, anchor);
        if (!start) {
            continue; // "31/02"
        }
        let stop = time?.stop && start.set(time.stop);
        if (stop && stop <= start) {
            stop = stop.plus({ days: 1 }); // "11pm-1am"
        }
        // an invalid time ("Friday 25:00") leaves the day alone
        const to = index + (time ? match.length : groups.day.length);
        slots.push({ index: from, length: to - from, start, stop, allDay: !time, dated: !!day });
    }
    return joinSlots(text, slots, grammar.lists);
}

/**
 * A time and its day are one slot: "3pm on Friday", "2:30pm today". Two days joined by a dash or
 * a word are a range: "Monday to Wednesday", but not "Monday and Wednesday".
 */
function joinSlots(text, slots, lists) {
    for (let i = slots.length - 2; i >= 0; i--) {
        const [first, last] = [slots[i], slots[i + 1]];
        const joiner = text
            .slice(first.index + first.length, last.index)
            .trim()
            .toLowerCase();
        const isWord = /^\p{L}{1,8}$/u.test(joiner) && !lists.has(joiner);
        const length = last.index + last.length - first.index;
        const [day, time] = first.dated ? [first, last] : [last, first];
        if (day.dated && day.allDay && !time.dated && (isWord || /^,?$/.test(joiner))) {
            const shift = {
                days: Math.round(day.start.diff(time.start.startOf("day"), "days").days),
            };
            const [start, stop] = [time.start.plus(shift), time.stop?.plus(shift)];
            slots.splice(i, 2, { ...time, index: first.index, length, start, stop, dated: true });
            continue;
        }
        let stop = last.start;
        if (stop <= first.start && first.start.diff(stop, "days").days < 7) {
            stop = stop.plus({ weeks: 1 }); // "Monday to Friday" written on a Thursday
        }
        const isRange = isWord || /^[-\u2013~]$/.test(joiner);
        if (isRange && first.allDay === last.allDay && !first.stop && stop > first.start) {
            slots.splice(i, 2, { ...first, length, stop: last.stop ?? stop });
        }
    }
    return slots;
}

/** What the day of a match is: a relative day, a weekday or a date. */
function readDay(groups, { days, months }) {
    if (groups.name) {
        return days.get(normalize(groups.name));
    }
    const month = groups.month1 ?? groups.month2;
    const date = {
        day: Number(groups.d ?? groups.d1 ?? groups.d2),
        month: month ? months.get(normalize(month))?.month : Number(groups.m),
    };
    const year = Number(groups.y ?? groups.y1 ?? groups.y2) || undefined;
    return { date, year, numeric: Boolean(groups.d) };
}

/** The start of the slot: the next weekday or time, the nearest date without a year. */
function resolveStart(day, time, anchor) {
    const today = anchor.startOf("day");
    let start = today;
    if (day?.date) {
        const years = day.year ? [day.year] : [-1, 0, 1].map((n) => anchor.year + n);
        start = years
            .map((year) => DateTime.fromObject({ ...day.date, year }, { zone: anchor.zone }))
            .filter((candidate) => candidate.isValid)
            .sort((a, b) => Math.abs(a - today) - Math.abs(b - today))[0];
    } else if (day) {
        start = today.plus({ days: day.offset ?? (day.weekday - anchor.weekday + 7) % 7 });
    }
    start = start?.set(time?.start ?? {});
    if (start && (!day || day.weekday) && start <= anchor) {
        // the next one: "Monday 9am" or "9am" written on Monday afternoon
        start = start.plus(day ? { weeks: 1 } : { days: 1 });
    }
    return start;
}

/** The possible hours of a time, the business hour first: "4" is 16:00 or 4:00. */
function readTime(groups, n, meridiems) {
    const value = groups[`value${n}`];
    if (!value) {
        return undefined;
    }
    const hour = Number(groups[`hour${n}`]);
    const minute = Number(groups[`minute${n}`] ?? 0);
    const word = groups[`meridiem${n}`];
    const meridiem = meridiems.get(word?.toLowerCase());
    const pm = (h) => (h % 12) + 12;
    let hours = [hour]; // "08:00", "16h", "16:00" are 24-hour clocks
    if (meridiem) {
        hours = hour >= 1 && hour <= 12 ? [meridiem === "pm" ? pm(hour) : hour % 12] : [];
    } else if (hour >= 1 && hour <= 12 && !/^0|h/i.test(value)) {
        hours = hour < 7 || hour === 12 ? [pm(hour), hour % 12] : [hour, pm(hour)];
    }
    if (minute > 59 || !hours.length || hours[0] > 23) {
        return null;
    }
    return { hours, minute, marked: isMarked(groups, n) };
}

/** A time alone needs a clock: "8AM", "14:00", "14h", not "8". */
function isMarked(groups, n) {
    const value = groups[`value${n}`];
    return Boolean(groups[`meridiem${n}`] || groups[`minute${n}`] || /h/i.test(value));
}

/** The start and stop of the times, null when there is none or one is invalid. */
function parseTimes(groups, meridiems) {
    const from = readTime(groups, 0, meridiems);
    const to = readTime(groups, 1, meridiems);
    if (!from || to === null) {
        return null;
    }
    let best = { start: { hour: from.hours[0], minute: from.minute } };
    let shortest = Infinity;
    // the shortest meeting, business hours first: "4-5pm", "11-1pm", "5pm to 10", "5 to 10"
    for (const stop of to?.hours ?? []) {
        for (const start of from.hours) {
            const minutes = (stop * 60 + to.minute - start * 60 - from.minute + 1440) % 1440;
            if ((minutes || 1440) < shortest) {
                shortest = minutes || 1440;
                best = {
                    start: { hour: start, minute: from.minute },
                    stop: { hour: stop, minute: to.minute },
                };
            }
        }
    }
    return { ...best, marked: from.marked || to?.marked };
}
