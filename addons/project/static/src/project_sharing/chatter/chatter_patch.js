import { Chatter } from "@mail/chatter/web_portal_project/chatter";
import { mergeProps } from "@mail/utils/common/hooks";
import { t, usePlugin, useProps } from "@odoo/owl";
import { ORM } from "@web/core/orm_plugin";
import { patch } from "@web/core/utils/patch";

patch(Chatter.prototype, {
    setup() {
        super.setup(...arguments);
        mergeProps(
            this.props,
            useProps({
                displayFollowButton: t.boolean(),
                isFollower: t.boolean(),
            })
        );
        Object.assign(this.state, {
            isFollower: this.props.isFollower,
        });
        this.orm = usePlugin(ORM);
    },

    get extraMessageFetchRouteParams() {
        const params = super.extraMessageFetchRouteParams;
        if (this.ancestors.projectSharingId) {
            params.share_only = true;
        }
        return params;
    },

    async toggleIsFollower() {
        this.state.isFollower = await this.orm.call(
            this.thread().model,
            "project_sharing_toggle_is_follower",
            [this.thread().id]
        );
    },
    onPostCallback() {
        super.onPostCallback();
        this.state.isFollower = true;
    },
});
