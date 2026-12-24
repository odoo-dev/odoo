// ! WARNING: this module cannot depend on modules not ending with ".hoot" (except libs) !

import { after } from "@odoo/hoot";

//-----------------------------------------------------------------------------
// Exports
//-----------------------------------------------------------------------------

/**
 * FullCalendar keeps the environment of the last calendars in global caches, with
 * their week number function: it would retain the modules of its test file.
 * The library is lazy loaded, so this is called after each loaded bundle.
 */
export function patchFullCalendar() {
    const { Calendar } = window.FullCalendar || {};
    if (!Calendar || Calendar === patchedCalendar) {
        return;
    }
    patchedCalendar = Calendar;
    const { render } = Calendar.prototype;
    Calendar.prototype.render = function () {
        render.apply(this, arguments);
        const { dateEnv } = this.getCurrentData();
        after(() => (dateEnv.weekNumberFunc = () => 0));
    };
}

//-----------------------------------------------------------------------------
// Internal
//-----------------------------------------------------------------------------

let patchedCalendar = null;
