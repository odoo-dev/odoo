/**
 * @typedef {import("@web/webclient/actions/action_service").ActionOptions} ActionOptions
 */

/**
 * @param {*} env
 * @param {string} actionXmlId
 * @param {Object} actionDescription
 * @param {ActionOptions} options
 */
export async function navigateTo(env, actionXmlId, actionDescription, options) {
    const actionService = env.services.action;
    let navigateActionDescription;
    const { views, view_mode, domain, context, name, res_model, res_id } = actionDescription;
    try {
        navigateActionDescription = await actionService.loadAction(actionXmlId, context);
        // Don't add secondary view types the action doesn't define (e.g. no form view on
        // Journal Items, so clicking a line keeps the attachment preview instead of opening it).
        const filteredViews = views
            .map(
                ([v, viewType], index) =>
                    navigateActionDescription.views.find(([, type]) => viewType === type) ||
                    (index === 0 && [v, viewType])
            )
            .filter(Boolean);

        navigateActionDescription = {
            ...navigateActionDescription,
            context,
            domain,
            name,
            res_model,
            res_id,
            view_mode,
            target: "current",
            views: filteredViews,
        };
    } catch {
        navigateActionDescription = {
            type: "ir.actions.act_window",
            name,
            res_model,
            res_id,
            views,
            target: "current",
            domain,
            context,
            view_mode,
        };
    } finally {
        await actionService.doAction(navigateActionDescription, options);
    }
}
