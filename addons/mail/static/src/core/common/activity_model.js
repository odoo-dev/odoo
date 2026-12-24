import { fields, Record } from "@mail/model/export";

export class Activity extends Record {
    static _name = "mail.activity";
    /** @type {number} */
    id;
    /** @type {boolean} */
    active;
    /** @type {string} */
    activity_category;
    activity_type_id = fields.One("mail.activity.type");
    /** @type {string|false} */
    activity_decoration;
    /** @type {Object[]} */
    attachment_ids;
    /** @type {boolean} */
    can_write;
    create_date = fields.Datetime();
    create_uid = fields.One("res.users");
    date_deadline = fields.Date();
    date_done = fields.Date();
    /** @type {string} */
    display_name;
    /** @type {string} */
    feedback;
    /** @type {string} */
    icon = "checklist";
    mail_template_ids = fields.Many("mail.template");
    note = fields.Html("");
    /** @type {string|false} */
    phone;
    /** @type {string} */
    res_model;
    /** @type {[number, string]} */
    res_model_id;
    /** @type {number} */
    res_id;
    /** @type {string} */
    res_name;
    role_id = fields.One("res.role");
    /** @type {'overdue'|'planned'|'today'} */
    state;
    /** @type {string} */
    summary;
    user_id = fields.One("res.users");
    /** @type {string} */
    write_date;
    /** @type {[number, string]} */
    write_uid;

    get thread() {
        return this.store["mail.thread"].insert({
            model: this.res_model,
            id: this.res_id,
        });
    }
}

Activity.register();
