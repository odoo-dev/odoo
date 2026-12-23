/**
 * @param {Array<[string, string]>} [selection]
 * @param {string} value
 * @returns {string} the label of ``value`` in ``selection``
 */
export function selectionLabel(selection, value) {
    return selection?.find(([key]) => key === value)?.[1] || value || "";
}

/**
 * @param {{ hp: number, max_hp: number }} player
 * @returns {number} the remaining hit points, as a percentage
 */
export function hpPercent(player) {
    return player.max_hp ? Math.round((100 * player.hp) / player.max_hp) : 0;
}

/**
 * @param {{ hp: number, max_hp: number }} player
 * @returns {string} a bootstrap background class reflecting the player's health
 */
export function hpColorClass(player) {
    const percent = hpPercent(player);
    if (percent > 50) {
        return "bg-success";
    }
    return percent > 25 ? "bg-warning" : "bg-danger";
}
