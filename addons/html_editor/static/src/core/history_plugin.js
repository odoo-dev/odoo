import { Plugin, shared } from "../plugin";
import { hasTouch } from "@web/core/browser/feature_detection";
import { withSequence } from "@html_editor/utils/resource";
import { _t } from "@web/core/l10n/translation";

/**
 * @typedef { Object } PreviewableOperation
 * @property { Function } commit
 * @property { Function } preview
 * @property { Function } revert
 */

/**
 * The types of the changes and state properties are the types of the data to
 * stage for these properties, and what their corresponding `apply` and `revert`
 * functions will receive as arguments.
 * These types must be serializable.
 *
 * @typedef { import("plugins").HistoryChangesProperties } HistoryChanges
 * @typedef { import("plugins").HistoryStateProperties } HistoryState
 * @typedef { keyof HistoryChanges } HistoryChangesId
 * @typedef { keyof HistoryState } HistoryStateId
 */
/**
 * A changes property provides the handlers for history changes matching its id.
 *
 * When the history replays data for a new commit, the commit holds what `apply`
 * and `revert` return: the data that replaying it actually applied, as one
 * item or a list (see `applyChanges` and `revertChanges`). If `apply` returns
 * nothing, the commit holds a copy of the applied data. `revert` must return
 * data that applying does the same as reverting the given data, unless that
 * data is never reverted while changes are staged. Data that holds the values
 * `before` and `after` the change can be declared with
 * `beforeAfterHistoryProperty`, which records reverting it as applying it with
 * these values swapped.
 *
 * `apply` and `revert` are synchronous: the history writes the commit of a
 * replay right after it, without waiting. To wait for an asynchronous
 * application, the code that stages data applies it itself (see the
 * `isApplied` option of `stage`).
 *
 * @template { HistoryChangesId } T
 * @typedef { Object } HistoryChangesProperty
 * @property { (data: HistoryChanges[T]) => HistoryChanges[T] | HistoryChanges[T][] | void } apply
 *     can return the data to stage when the history replays the given data
 * @property { (data: HistoryChanges[T]) => HistoryChanges[T] | HistoryChanges[T][] | void } revert
 *     returns the data to stage when the history replays the given data
 * @property { () => HistoryChanges[T][] } [takeSnapshot] callback returning data
 *                                                     for a snapshot commit
 */
/** @typedef { { [Id in HistoryChangesId]?: HistoryChangesProperty<Id> }[] } history_changes_properties */
/**
 * A state property provides the handlers for history state matching its id.
 *
 * The state describes a commit rather than a change. It is kept when changes
 * are discarded, and save points restore it as is.
 *
 * @template { HistoryStateId } Id
 * @typedef {Object} HistoryStateProperty
 * @property {Id} id
 * @property {(value: HistoryState[Id]) => void} [apply]
 * @property {(value: HistoryState[Id]) => void} [revert]
 * @property {() => HistoryState[Id]} [takeSnapshot] callback returning state
 *                                                      for a snapshot commit
 */
/**
 * A state property without handlers is declared by its id alone.
 *
 * @typedef { (HistoryStateId | { [Id in HistoryStateId]: HistoryStateProperty<Id> }[HistoryStateId])[] } history_state_properties
 */
/**
 * @typedef { Object } HistoryHistoryState
 * @property { number } author_timestamp When the author started the changes of
 *                                       the draft.
 */

/**
 * @typedef { ((commit: HistoryCommit, options: { restoreSelection: boolean }) => void)[] } on_apply_history_commit_handlers
 * @typedef { ((commit: HistoryCommit) => void)[] } on_committed_to_history_handlers
 * @typedef { ((lastCommitUndone: HistoryCommit<"standard" | "redo"> | undefined) => void)[] } on_history_commit_undone_handlers
 * @typedef { ((lastCommitRedone: HistoryCommit<"undo"> | undefined) => void)[] } on_history_commit_redone_handlers
 * @typedef { (() => void)[] } on_history_rebased_handlers
 * @typedef { (() => void)[] } on_history_replayed_handlers
 * @typedef { (() => void)[] } on_history_reset_handlers
 * @typedef { ((newCommit: HistoryCommit) => void)[] } on_remote_history_commit_applied_handlers
 * @typedef { ((commit: HistoryCommit, options: { restoreFocus: boolean }) => void)[] } on_revert_history_commit_handlers
 * @typedef { ((savePoint: HistoryCommit<"savePoint">) => void)[] } on_savepoint_restored_handlers
 * @typedef { ((type: HistoryCommitType) => void)[] } on_will_collect_history_draft_handlers
 * @typedef { (() => void)[] } on_will_discard_staged_changes_handlers
 * @typedef { (() => void)[] } on_will_preview_handlers
 * @typedef { (() => void)[] } on_will_replay_history_handlers
 * @typedef { (() => void)[] } on_will_reset_history_handlers
 *
 * @typedef { ((commit: HistoryCommit) => boolean | undefined)[] } is_history_commit_reversible_predicates
 */

export const COMMIT_DEBOUNCE_DELAY = 250;
export const HISTORY_COMMIT_TYPES = /** @type {const} */ ({
    STANDARD: "standard",
    UNDO: "undo",
    REDO: "redo",
    RESTORE: "restore",
    SAVEPOINT: "savePoint",
    STASH: "stash",
});

/**
 * Declare a changes property whose data holds the values `before` and `after`
 * the change, which have the same type: applying it sets `after`, and
 * reverting it applies the data with these values swapped, which is what the
 * history records.
 *
 * @template { unknown } T
 * @template { { before: T, after: T } } [U={ before: T, after: T }]
 * @param { (value: T, data: U) => void } setValue
 * @returns { { apply: (data: U) => void, revert: (data: U) => U } }
 */
export function beforeAfterHistoryProperty(setValue) {
    return {
        apply: (data) => {
            setValue(data.after, data);
        },
        revert: (data) => {
            const swappedData = { ...data, before: data.after, after: data.before };
            setValue(swappedData.after, swappedData);
            return swappedData;
        },
    };
}

export class HistoryPlugin extends Plugin {
    static id = "history";
    static dependencies = ["domReferenceMap"];
    static shared = shared([
        "commit",
        "stash",
        "unstash",
        "undo",
        "redo",
        "canUndo",
        "canRedo",
        "stage",
        "getStaged",
        "getCommits",
        "reset",
        "createSnapshotCommit",
        "insertRemoteCommit",

        // State
        "getIsReplaying",
        "getIsRecording",

        // Preview
        "getIsPreviewing",
        "makePreviewableOperation",
        "makePreviewableAsyncOperation",
        "makeSavePoint",
    ]);
    /** @type {import("plugins").EditorResources} */
    resources = {
        user_commands: [
            {
                id: "historyUndo",
                description: _t("Undo"),
                icon: "undo",
                run: this.undo.bind(this),
            },
            {
                id: "historyRedo",
                description: _t("Redo"),
                icon: "redo",
                run: this.redo.bind(this),
            },
        ],
        ...(hasTouch() && {
            toolbar_groups: withSequence(5, { id: "historyMobile" }),
            toolbar_items: [
                {
                    id: "undo",
                    groupId: "historyMobile",
                    commandId: "historyUndo",
                    isDisabled: () => !this.canUndo(),
                    namespaces: ["compact", "expanded"],
                },
                {
                    id: "redo",
                    groupId: "historyMobile",
                    commandId: "historyRedo",
                    isDisabled: () => !this.canRedo(),
                    namespaces: ["compact", "expanded"],
                },
            ],
        }),
        shortcuts: [
            { hotkey: "control+z", commandId: "historyUndo", global: true },
            { hotkey: "control+y", commandId: "historyRedo", global: true },
            { hotkey: "control+shift+z", commandId: "historyRedo", global: true },
        ],

        on_editor_started_handlers: () => {
            this.reset();
        },
        on_will_reset_history_handlers: () => this.stage("author_timestamp", Date.now()),

        // Data

        history_state_properties: {
            id: "author_timestamp",
            takeSnapshot: () => this.getStaged("author_timestamp"),
        },
    };

    setup() {
        this.clearStage();
        /** @type {Map<HistoryChangesId, HistoryChangesProperty<HistoryChangesId>>} */
        this.changesProperties = new Map();
        /** @type {Map<HistoryStateId, Omit<HistoryStateProperty<HistoryStateId>, "id">>} */
        this.stateProperties = new Map();
        const addProperty = (properties, id, handlers) => {
            if (this.changesProperties.has(id) || this.stateProperties.has(id)) {
                throw new Error(`Duplicate history data: ${id}`);
            }
            properties.set(id, handlers);
        };
        for (const properties of this.getResource("history_changes_properties")) {
            for (const [id, handlers] of Object.entries(properties)) {
                addProperty(this.changesProperties, id, handlers);
            }
        }
        for (const property of this.getResource("history_state_properties")) {
            const { id, ...handlers } = typeof property === "string" ? { id: property } : property;
            addProperty(this.stateProperties, id, handlers);
        }
        this.stage("author_timestamp", Date.now());
        this._onKeyupResetContenteditableNodes = [];
        this.addDomListener(this.document, "beforeinput", this.onDocumentBeforeInput.bind(this));
        this.addDomListener(this.document, "input", this.onDocumentInput.bind(this));
        /** @type { HistoryCommit<"stash">[] } */
        this.currentStash = [];
        /**
         * Whether the changes made now are staged, which they are unless the
         * history replays changes it already holds without making a new commit
         * from them (see `withoutRecording`). State data is staged either
         * way.
         */
        this.isRecording = true;
        /** Whether the history is currently replaying changes that it holds (see `replay`). */
        this.isReplaying = false;
    }

    /**
     * Reset the history. If commits are provided, apply them into the blank DOM
     * of the editor and start the history with these commits.
     *
     * @param { HistoryCommit[] } [commits]
     */
    reset(commits) {
        this.clearStage();
        this.trigger("on_will_reset_history_handlers");
        this.commits = commits || [this.createSnapshotCommit()];
        /** @type {Set<HistoryCommitId>} Commits reverted by undo/redo operations */
        this.revertedCommits = new Set();
        /** @type {Set<HistoryCommitId>} Commits reverted by restoring to a save point */
        this.discardedCommits = new Set();
        if (commits) {
            this.withoutRecording(() => {
                this.editable.replaceChildren();
                commits.forEach(this.applyCommit.bind(this));
            });
            this.trigger("on_history_rebased_handlers");
        }
        this.trigger("on_history_reset_handlers");
    }

    clearStage() {
        /** @type { Partial<HistoryChanges | HistoryState> } */
        this.stagedData = {};
    }

    // ===============
    // Core public API
    // ===============

    /**
     * Create a commit from the draft and write it to history.
     *
     * @param { Partial<HistoryCommitHeaders<"standard">> } [initialHeaders = {}]
     * @returns { HistoryCommit<"standard"> | false }
     */
    commit(initialHeaders = {}) {
        // Set the type of the commit here. That way, the state of undo and redo
        // is truly accessible when executing the `onChange` callback. It is
        // useful for external components if they execute `can(Undo|Redo)`.
        const commit = this.createCommit(HISTORY_COMMIT_TYPES.STANDARD, {
            batchable: false, // possibly overridden by `initialHeaders`
            ...initialHeaders,
        });
        return this.appendCommit(commit);
    }

    /**
     * Undo the last undo-able batch of commits.
     */
    undo() {
        this.reverse(HISTORY_COMMIT_TYPES.UNDO);
    }

    /**
     * Redo the last redo-able batch of commits.
     */
    redo() {
        this.reverse(HISTORY_COMMIT_TYPES.REDO);
    }

    /**
     * Gather all staged changes and add them to the stash for later use. Then
     * discard those changes.
     */
    stash() {
        this.currentStash.push(this.createCommit(HISTORY_COMMIT_TYPES.STASH));
        this.discard();
    }

    /**
     * Take the commit at the given index in the stash (or the last one by
     * default), apply its changes and remove it from the stash.
     *
     * /!\ Conflicts may occur and are not handled so use with care.
     *
     * @param { number } [index = -1]
     */
    unstash(index = -1) {
        if (this.currentStash.length > index) {
            const stashedCommit = this.currentStash.splice(index, 1)[0];
            this.applyCommit(stashedCommit);
        }
    }

    /**
     * Stage data for a property (by id), to be collected into the next commit:
     * - the value of a state property, which replaces the state staged for it;
     * - or data of a changes property, which is applied (unless it already is)
     *   and added to the data staged for it, unless changes aren't staged (see
     *   `withoutRecording`).
     * Staged data is immutable and should be serializable.
     *
     * @template { HistoryChangesId | HistoryStateId } T
     * @param {T} id
     * @param {T extends HistoryChangesId ? HistoryChanges[T] : HistoryState[T & HistoryStateId]} data
     * @param {Object} [options]
     * @param {boolean} [options.isApplied = false] true if the caller applies
     *                  the changes to stage itself, false otherwise (irrelevant
     *                  for state data)
     */
    stage(id, data, { isApplied = false } = {}) {
        const changesProperty = this.changesProperties.get(id);
        if (changesProperty || this.stateProperties.has(id)) {
            try {
                data = structuredClone(data);
            } catch {
                console.warn(`The data staged for history property ${id} can't be serialized.`);
            }
            if (changesProperty) {
                // Handle a change.
                if (this.isRecording) {
                    (this.stagedData[id] ??= []).push(data);
                }
                if (!isApplied) {
                    changesProperty.apply(data);
                }
            } else {
                // Handle a state.
                this.stagedData[id] = data;
            }
        } else {
            console.warn(`Cannot stage unknown history data: ${id}`);
        }
    }

    /**
     * Return staged data for the registered property matching the given id.
     * The data staged for a changes property is a list that staging more data
     * adds to: copy it to keep it as is.
     *
     * @template { HistoryChangesId | HistoryStateId } T
     * @param {T} id
     * @returns {(T extends HistoryChangesId ? HistoryChanges[T][] : HistoryState[T & HistoryStateId]) | undefined}
     */
    getStaged(id) {
        if (this.changesProperties.has(id) || this.stateProperties.has(id)) {
            return this.stagedData[id];
        } else {
            console.warn(`Cannot get the data for an unknown history property: ${id}`);
        }
    }

    /**
     * Discard the staged changes: notify plugins to stage anything they need
     * discarded, then revert the changes and clear the stage of changes. State
     * properties remain staged.
     */
    discard() {
        this.trigger("on_will_discard_staged_changes_handlers");
        /** @type { HistoryCommitChanges } */
        const stagedChanges = {};
        for (const id of this.changesProperties.keys()) {
            stagedChanges[id] = this.stagedData[id];
            delete this.stagedData[id];
        }
        this.withoutRecording(() => this.revertChanges(stagedChanges));
    }

    /**
     * Return whether the given commit has changes.
     *
     * @param { HistoryCommit } commit
     * @returns { boolean }
     */
    hasChanges(commit) {
        return [...this.changesProperties.keys()].some((id) => commit.changes[id]?.length);
    }

    /**
     * Return a copy of the list of commits recorded in history.
     *
     * @returns { HistoryCommit[] }
     */
    getCommits() {
        return [...this.commits];
    }

    // ====================
    // Commit data handling
    // ====================

    /**
     * Create a commit or savepoint of the given type from the draft: with the
     * given headers, completed by this plugin, and the data collected from the
     * draft, after letting plugins stage the values they compute when it is
     * collected.
     *
     * @template { HistoryCommitType } [T="standard"]
     * @param { T } type The type of the commit or savepoint.
     * @param { Partial<HistoryCommitHeaders<T>> } [headers = {}]
     * @returns { HistoryCommit<T> }
     */
    createCommit(type, headers = {}) {
        // Set the timestamp of the commit or keep the timestamp of the commit
        // it reverts:
        headers.timestamp ??= Date.now();
        headers.previous_commit_id = this.commits?.at(-1)?.id;
        const commit = new HistoryCommit({ type, headers });
        this.trigger("on_will_collect_history_draft_handlers", type);
        for (const id of this.changesProperties.keys()) {
            if (this.stagedData[id] !== undefined) {
                // Copy it, as staging more data adds to it (after a savepoint).
                commit.changes[id] = [...this.stagedData[id]];
            }
        }
        for (const id of this.stateProperties.keys()) {
            if (this.stagedData[id] !== undefined) {
                commit.state[id] = this.stagedData[id];
            }
        }
        return commit;
    }

    // =======================
    // Commit creation/writing
    // =======================

    /**
     * Record the given commit in the history, if it contains any changes.
     * Otherwise, return `false`.
     *
     * @template { WritableHistoryCommitType } T
     * @param { HistoryCommit<T> } commit
     * @returns { HistoryCommit<T> | false }
     */
    appendCommit(commit) {
        // @todo @phoenix should we allow to pause the making of a commit?
        // if (!this.commitsActive) {
        //     return;
        // }
        // @todo @phoenix link zws plugin
        // this._resetLinkZws();
        // @todo @phoenix sanitize plugin
        // this.sanitize();

        if (this.hasChanges(commit)) {
            this.commits.push(commit);
            // @todo @phoenix add this in the linkzws plugin.
            // this._setLinkZws();
            this.clearStage();
            this.stage("author_timestamp", Date.now());
            // Notify of changes.
            this.trigger("on_committed_to_history_handlers", commit);
            this.config.onChange?.({ isPreviewing: this.isPreviewing });
            return commit;
        } else {
            return false;
        }
    }

    /**
     * Create and return a "snapshot" commit, which recreates the current state
     * from an empty one with the snapshots of the data.
     *
     * @returns { HistoryCommit<"standard"> }
     */
    createSnapshotCommit() {
        /** @type { HistoryCommitChanges } */
        const changes = {};
        /** @type { HistoryCommitState } */
        const state = {};
        for (const [properties, values] of [
            [this.changesProperties, changes],
            [this.stateProperties, state],
        ]) {
            for (const [id, { takeSnapshot }] of properties) {
                if (takeSnapshot) {
                    values[id] = takeSnapshot();
                }
            }
        }
        return new HistoryCommit({ id: this.commits?.at(-1)?.id, changes, state });
    }

    // ===========================
    // Commit application/reversal
    // ===========================

    /**
     * Replay changes that the history already holds (applying, reverting or
     * discarding them), notifying plugins before and after, so that they don't
     * react to what the replay changes: what they did in reaction to those
     * changes when they were first made is part of what is replayed.
     * A plugin can stage what replaying its data changes rather than a copy
     * of it (see `HistoryChangesProperty`).
     *
     * @param { () => void } operation
     * @returns { void }
     */
    replay(operation) {
        this.trigger("on_will_replay_history_handlers");
        this.isReplaying = true;
        try {
            operation();
        } finally {
            this.isReplaying = false;
            this.trigger("on_history_replayed_handlers");
        }
    }

    /**
     * Return whether the history replays changes that it holds: plugins must
     * not react to what changes meanwhile (see `replay`). It doesn't while it
     * notifies plugins before and after the replay.
     *
     * @returns { boolean }
     */
    getIsReplaying() {
        return this.isReplaying;
    }

    /**
     * Call the given operation without staging the changes it makes (see
     * `stage`): it replays changes that the history already holds, without
     * making a new commit from them (resetting or rebasing the history,
     * discarding or unstashing the draft).
     *
     * @param { () => void } operation
     */
    withoutRecording(operation) {
        const wasRecording = this.isRecording;
        this.isRecording = false;
        try {
            operation();
        } finally {
            this.isRecording = wasRecording;
        }
    }

    /**
     * Return whether the changes made now are staged (see
     * `withoutRecording`).
     *
     * @returns { boolean }
     */
    getIsRecording() {
        return this.isRecording;
    }

    /**
     * Apply the changes of the given commit, then let the plugins that subscribe
     * to `on_apply_history_commit_handlers` react to it. What they change in
     * reaction isn't replayed, so it's staged like any new change.
     *
     * @param { HistoryCommit } commit
     * @param { Object } [params = {}]
     * @param { boolean } [params.restoreSelection = false]
     */
    applyCommit(commit, { restoreSelection = false } = {}) {
        this.applyChanges(commit.changes);
        this.trigger("on_apply_history_commit_handlers", commit, { restoreSelection });
    }

    /**
     * Revert the changes of the given commit, then let the plugins that subscribe
     * to `on_revert_history_commit_handlers` react to it. What they change in
     * reaction isn't replayed, so it's staged like any new change.
     *
     * @param { HistoryCommit } commit
     * @param { Object } [params = {}]
     * @param { boolean } [params.restoreFocus = true]
     */
    revertCommit(commit, { restoreFocus = true } = {}) {
        this.revertChanges(commit.changes);
        this.trigger("on_revert_history_commit_handlers", commit, { restoreFocus });
    }

    /**
     * Replay the given changes by applying them. Unless changes aren't staged
     * (see `withoutRecording`), stage for a new commit the data that `apply`
     * returns, or else a copy of the applied data, so that applying the commit
     * does the same.
     *
     * @param { HistoryCommitChanges } changes
     */
    applyChanges(changes) {
        this.replay(() => {
            for (const [id, { apply }] of this.changesProperties) {
                for (const data of changes[id] ?? []) {
                    let appliedData = apply(data);
                    if (appliedData instanceof Promise) {
                        throw new Error(
                            `The \`apply\` handler of the history property "${id}" returned a promise: it must be synchronous, as the history doesn't wait for it.`
                        );
                    }
                    if (this.isRecording) {
                        if (appliedData === undefined) {
                            // If `apply` didn't return data to stage, stage the
                            // data that was applied instead.
                            appliedData = [data];
                        }
                        appliedData = Array.isArray(appliedData) ? appliedData : [appliedData];
                        for (const stagedData of appliedData) {
                            this.stage(id, stagedData, { isApplied: true });
                        }
                    }
                }
            }
        });
    }

    /**
     * Replay the given changes by reverting them, last first. Unless changes
     * aren't staged (see `withoutRecording`), stage for a new commit the data
     * that `revert` returns, which applying does the same.
     *
     * @param { HistoryCommitChanges } changes
     */
    revertChanges(changes) {
        this.replay(() => {
            for (const [id, { revert }] of this.changesProperties) {
                for (const data of (changes[id] ?? []).toReversed()) {
                    let appliedData = revert(data);
                    if (appliedData instanceof Promise) {
                        throw new Error(
                            `The \`revert\` handler of the history property "${id}" returned a promise: it must be synchronous, as the history doesn't wait for it.`
                        );
                    }
                    if (this.isRecording) {
                        if (appliedData === undefined) {
                            // The data needs to be inverted and it's impossible
                            // to guess how so `revert` must return the data to
                            // stage.
                            throw new Error(
                                `Reverting data of the history property "${id}" can't be recorded: its \`revert\` handler returned no data to stage.`
                            );
                        }
                        appliedData = Array.isArray(appliedData) ? appliedData : [appliedData];
                        for (const stagedData of appliedData) {
                            this.stage(id, stagedData, { isApplied: true });
                        }
                    }
                }
            }
        });
    }

    /**
     * Call the `apply` hooks of the state properties with the values of the
     * given commit, which is applied to create a new commit.
     *
     * @param { HistoryCommit } commit
     * @returns { void }
     */
    applyStateProperties(commit) {
        for (const [id, { apply }] of this.stateProperties) {
            if (id in commit.state) {
                apply?.(commit.state[id]);
            }
        }
    }

    /**
     * Call the `revert` hooks of the state properties with the values of the
     * given commit, which is reverted to create a new commit.
     *
     * @param { HistoryCommit } commit
     * @returns { void }
     */
    revertStateProperties(commit) {
        for (const [id, { revert }] of this.stateProperties) {
            if (id in commit.state) {
                revert?.(commit.state[id]);
            }
        }
    }

    // ============================
    // Reversal (undo/redo) helpers
    // ============================

    /**
     * Undo or redo the last batch of commits that can be undone or redone.
     *
     * @template { Extract<HistoryCommitType, "undo" | "redo"> } T
     * @param {T} type
     */
    reverse(type) {
        this.discard();
        const commitsToReverse = this.getNextCommitsToReverse(type);
        if (!commitsToReverse.length) {
            return;
        }
        /** @type { type extends "undo" ? HistoryCommit<"standard" | "redo"> : HistoryCommit<"undo"> } */
        let reversedCommit;
        for (reversedCommit of commitsToReverse) {
            this.revertCommit(reversedCommit);
            this.revertStateProperties(reversedCommit);
            this.revertedCommits.add(reversedCommit.id);
            this.appendCommit(
                this.createCommit(type, {
                    batchable: reversedCommit.headers.batchable,
                    timestamp: reversedCommit.headers.timestamp,
                    related_commit_id: reversedCommit.id,
                })
            );
        }
        this.trigger(
            type === HISTORY_COMMIT_TYPES.UNDO
                ? "on_history_commit_undone_handlers"
                : "on_history_commit_redone_handlers",
            reversedCommit
        );
    }

    /**
     * Return the index in the history of the next commit to undo or redo, or -1
     * if none could be found.
     *
     * @param {Extract<HistoryCommitType, "undo" | "redo">} type
     * @param { number } [fromIndex = this.commits.length] commit index from which to search
     * @returns { number }
     */
    getNextCommitToReverseIndex(type, fromIndex = this.commits.length) {
        // Do not undo/redo the initial commit.
        for (let index = fromIndex - 1; index > 0; index--) {
            const commit = this.commits[index];
            if (this.isCommitReversible(commit) && !this.discardedCommits.has(commit.id)) {
                if (
                    type === HISTORY_COMMIT_TYPES.REDO &&
                    commit.type === HISTORY_COMMIT_TYPES.STANDARD
                ) {
                    return -1;
                } else if (
                    !this.revertedCommits.has(commit.id) &&
                    // Go back to first commit that can be undone.
                    ((type === HISTORY_COMMIT_TYPES.UNDO &&
                        [HISTORY_COMMIT_TYPES.STANDARD, HISTORY_COMMIT_TYPES.REDO].includes(
                            commit.type
                        )) ||
                        // Look for an "undo" commit that has not yet been redone.
                        (type === HISTORY_COMMIT_TYPES.REDO &&
                            commit.type === HISTORY_COMMIT_TYPES.UNDO))
                ) {
                    return index;
                }
            }
        }
        // There are no commits left to be undone/redone, return an index that
        // does not point to any commit
        return -1;
    }

    /**
     * Return the commits to be reverted/redone by a single undo or redo.
     *
     * @template { Extract<HistoryCommitType, "undo" | "redo"> } T
     * @param { T } type
     * @returns { (T extends "undo" ? HistoryCommit<"standard" | "redo"> : HistoryCommit<"undo">)[] }
     */
    getNextCommitsToReverse(type) {
        let referenceCommitIndex = this.getNextCommitToReverseIndex(type);
        // Do not undo/redo the initial commit.
        if (referenceCommitIndex <= 0) {
            return [];
        }
        let nextCommitIndex = this.getNextCommitToReverseIndex(type, referenceCommitIndex);
        const result = [this.commits[referenceCommitIndex]];
        while (
            nextCommitIndex >= 0 &&
            this.canCommitsBeBatched(referenceCommitIndex, nextCommitIndex)
        ) {
            result.push(this.commits[nextCommitIndex]);
            referenceCommitIndex = nextCommitIndex;
            nextCommitIndex = this.getNextCommitToReverseIndex(type, nextCommitIndex);
        }
        return result;
    }

    /**
     * Return true if there is at least one commit in history that can be
     * undone, false otherwise.
     *
     * @returns { boolean }
     */
    canUndo() {
        return this.getNextCommitToReverseIndex(HISTORY_COMMIT_TYPES.UNDO) > 0;
    }

    /**
     * Return true if there is at least one commit in history that can be
     * redone, false otherwise.
     *
     * @returns { boolean }
     */
    canRedo() {
        return this.getNextCommitToReverseIndex(HISTORY_COMMIT_TYPES.REDO) > 0;
    }

    /**
     * Return true if commits can be batched in a single revision (undo/redo),
     * false otherwise.
     * Currrently: commits with a single mutation on the same text node.
     *
     * @param { number } index1
     * @param { number } index2
     * @returns { boolean }
     */
    canCommitsBeBatched(index1, index2) {
        const commit1 = this.commits[index1];
        const commit2 = this.commits[index2];
        if (!commit1.headers.batchable || !commit2.headers.batchable) {
            return false;
        }
        // Keep only if close enough in time.
        if (
            Math.abs(commit1.headers.timestamp - commit2.headers.timestamp) > COMMIT_DEBOUNCE_DELAY
        ) {
            return false;
        }
        return true;
    }

    // ===========================
    // Collaboration compatibility
    // ===========================

    /**
     * Insert a commit at the given index in the history.
     *
     * @param { HistoryCommit } newCommit
     * @param { number } index
     */
    insertRemoteCommit(newCommit, index) {
        // The last commit is an uncommited draft, revert it first.
        this.stash();
        const commitsAfterNewCommit = this.commits.slice(index);
        this.withoutRecording(() => {
            for (const commitToRevert of commitsAfterNewCommit.slice().reverse()) {
                this.revertCommit(commitToRevert);
            }
            this.applyCommit(newCommit);
            this.trigger("on_remote_history_commit_applied_handlers", newCommit);
            this.commits.splice(index, 0, newCommit);
            for (const commitToApply of commitsAfterNewCommit) {
                this.applyCommit(commitToApply);
            }
        });
        // Reapply the uncommitted draft, since this is not an operation that
        // should cancel it.
        this.unstash();
        this.trigger("on_history_rebased_handlers");
    }

    /**
     * Give a chance to other plugins to prevent the reversal of the given
     * commit. Return true if it's reversible, false otherwise.
     *
     * @param { HistoryCommit } commit
     * @returns { boolean }
     */
    isCommitReversible(commit) {
        return this.checkPredicates("is_history_commit_reversible_predicates", commit) ?? true;
    }

    // =======
    // Preview
    // =======

    /**
     * Returns a function that can be later called to revert history to the
     * current state.
     *
     * @returns { Function }
     */
    makeSavePoint() {
        const savePoint = this.createCommit(HISTORY_COMMIT_TYPES.SAVEPOINT);
        // The last commit when the savepoint is made, which restoring it goes
        // back to.
        const relatedCommitId = this.commits.at(-1).id;
        let hasBeenRestored = false;
        return () => {
            if (hasBeenRestored) {
                return;
            }
            this.discard();
            const isLastCommit = relatedCommitId === this.commits.at(-1).id;
            const index = this.commits.findLastIndex((commit) => commit?.id === relatedCommitId);
            const commitsToRestore = this.commits.slice(index === -1 ? 1 : index + 1).reverse();
            /** @type { HistoryCommit[] } */
            const irreversibleCommits = [];
            for (const commitToRestore of commitsToRestore) {
                const isReversible = this.isCommitReversible(commitToRestore);
                // Savepoint restoration is used for previews, so keep focus on the
                // external UI (for example the color picker) while reverting the
                // underlying history commit.
                this.revertCommit(commitToRestore, { restoreFocus: false });
                this.revertStateProperties(commitToRestore);
                if (isReversible) {
                    this.discardedCommits.add(commitToRestore.id);
                } else {
                    irreversibleCommits.unshift(commitToRestore);
                }
            }
            // Re-apply every non reversible commit (typically collaborators commits).
            for (const irreversibleCommit of irreversibleCommits) {
                this.applyCommit(irreversibleCommit, { restoreSelection: true });
                this.applyStateProperties(irreversibleCommit);
            }
            if (!isLastCommit) {
                // Register the restoration as a new "restore" commit (prevent
                // undo).
                this.appendCommit(
                    this.createCommit(HISTORY_COMMIT_TYPES.RESTORE, {
                        related_commit_id: relatedCommitId,
                    })
                );
            }
            // Bring back the draft as it was when the savepoint was made, which
            // `discard` reverted so that the restore commit doesn't hold it:
            // replaying it applies and stages it again, still uncommitted.
            this.applyChanges(savePoint.changes);
            for (const id of this.stateProperties.keys()) {
                this.stage(id, savePoint.state[id]);
            }
            hasBeenRestored = true;
            this.trigger("on_savepoint_restored_handlers", savePoint);
        };
    }

    /**
     * Return a object containing functions meant to preview, apply, and revert
     * an operation.
     *
     * @param { Function } operation
     * @returns { PreviewableOperation }
     */
    makePreviewableOperation(operation) {
        let revertOperation = () => {};

        return {
            preview: (...args) => {
                revertOperation();
                revertOperation = this.makeSavePoint();
                this.isPreviewing = true;
                this.trigger("on_will_preview_handlers");
                operation(...args);
                // todo: We should not add a commit on preview as it would send
                // unnecessary commits in collaboration and let the other peer
                // see what we preview.
                //
                // The operation should be similar to the 'commit' (normalize
                // etc...) hence the call to 'commit' (but we need to remove it
                // for the collaboration).
                this.commit();
            },
            commit: (...args) => {
                revertOperation();
                this.isPreviewing = false;
                operation(...args);
                this.commit();
            },
            revert: () => {
                revertOperation();
                revertOperation = () => {};
                this.isPreviewing = false;
            },
        };
    }

    /**
     * Return a object containing functions meant to preview, apply, and revert
     * an asynchronous operation.
     *
     * @param { Function } operation
     * @returns { PreviewableOperation }
     */
    makePreviewableAsyncOperation(operation) {
        let revertOperation = async () => {};

        return {
            preview: async (...args) => {
                await revertOperation();
                const { promise, resolve } = Promise.withResolvers();
                const revertSavePoint = this.makeSavePoint();
                revertOperation = async () => {
                    await promise;
                    revertSavePoint();
                };
                this.isPreviewing = true;
                this.trigger("on_will_preview_handlers");
                try {
                    await operation(...args);
                } catch (error) {
                    revertSavePoint();
                    throw error;
                } finally {
                    resolve();
                }
                if (this.isDestroyed) {
                    return;
                }
                // todo: We should not add a commit on preview as it would send
                // unnecessary commits in collaboration and let the other peer
                // see what we preview.
                //
                // The operation should be similar to the 'commit' (normalize
                // etc...) hence the call to 'commit' (but we need to remove it
                // for the collaboration).
                this.commit();
            },
            commit: async (...args) => {
                await revertOperation();
                this.isPreviewing = false;
                const revertSavePoint = this.makeSavePoint();
                try {
                    await operation(...args);
                } catch (error) {
                    revertSavePoint();
                    throw error;
                }
                if (this.isDestroyed) {
                    return;
                }
                this.commit();
            },
            revert: async () => {
                if (this.isDestroyed) {
                    return;
                }
                await revertOperation();
                revertOperation = () => {};
                this.isPreviewing = false;
            },
        };
    }

    /**
     * Return true if a preview is in progress, false otherwise.
     *
     * @returns { boolean }
     */
    getIsPreviewing() {
        return !!this.isPreviewing;
    }

    // =============
    // DOM Listeners
    // =============

    /**
     * @param { InputEvent } ev
     */
    onDocumentBeforeInput(ev) {
        if (this.editable.contains(ev.target)) {
            return;
        }
        if (["historyUndo", "historyRedo"].includes(ev.inputType)) {
            this._onKeyupResetContenteditableNodes.push(
                ...this.editable.querySelectorAll("[contenteditable=true]")
            );
            if (this.editable.getAttribute("contenteditable") === "true") {
                this._onKeyupResetContenteditableNodes.push(this.editable);
            }

            for (const node of this._onKeyupResetContenteditableNodes) {
                node.setAttribute("contenteditable", false);
            }
        }
    }

    /**
     * @param { InputEvent } ev
     */
    onDocumentInput(ev) {
        if (
            ["historyUndo", "historyRedo"].includes(ev.inputType) &&
            this._onKeyupResetContenteditableNodes.length
        ) {
            for (const node of this._onKeyupResetContenteditableNodes) {
                node.setAttribute("contenteditable", true);
            }
            this._onKeyupResetContenteditableNodes = [];
        }
    }
}

/**
 * @typedef { string } HistoryCommitId
 * @typedef { typeof HISTORY_COMMIT_TYPES[keyof typeof HISTORY_COMMIT_TYPES] } HistoryCommitType
 * @typedef { Exclude<HistoryCommitType, "savePoint" | "stash"> } WritableHistoryCommitType
 */
/**
 * The changes of a commit: the data of its changes properties, which applying
 * the commit applies. For an undo, redo or restore commit, they are what its
 * replay did: the data that its properties returned for what they applied or
 * reverted, or else a copy of the data it applied (see
 * `HistoryChangesProperty`), the DOM mutations that the replay made, and the
 * changes that plugins made in reaction.
 *
 * @typedef { { [Id in HistoryChangesId]?: HistoryChanges[Id][] } } HistoryCommitChanges
 */
/**
 * What the history records of a commit when it writes it: the commit before
 * it, the commit that an undo, redo or restore commit replays, when it was
 * made, and whether it can be undone together with the commits next to it.
 *
 * @template { HistoryCommitType } [T=WritableHistoryCommitType]
 * @typedef { {
 *   timestamp?: number,
 *   previous_commit_id?: HistoryCommitId,
 * } & (
 *   T extends "savePoint" | "restore" | "stash"
 *     ? {}
 *     : { batchable: boolean }
 * ) & (
 *   T extends "standard" | "stash" | "savePoint"
 *     ? {}
 *     : { related_commit_id: HistoryCommitId }
 * ) } HistoryCommitHeaders<T>
 */
/**
 * @typedef { { [Id in HistoryStateId]?: HistoryState[Id] } } HistoryCommitState
 */

/**
 * @template { HistoryCommitType } [T=WritableHistoryCommitType]
 */
export class HistoryCommit {
    /**
     * @param { Object } [params = {}]
     * @param { HistoryCommitId } [params.id = this.generateId()]
     * @param { T } [params.type = HISTORY_COMMIT_TYPES.STANDARD]
     * @param { HistoryCommitHeaders<T> } [params.headers = {}]
     * @param { HistoryCommitChanges } [params.changes = {}]
     * @param { HistoryCommitState } [params.state = {}]
     */
    constructor({
        id = this.generateId(),
        type = HISTORY_COMMIT_TYPES.STANDARD,
        headers = {},
        changes = {},
        state = {},
    } = {}) {
        /** @type { HistoryCommitId } */
        this.id = id;
        /** @type { T } */
        this.type = type;
        /** @type { HistoryCommitHeaders<T> } */
        this.headers = headers;
        /** @type { HistoryCommitChanges } */
        this.changes = changes;
        /** @type { HistoryCommitState } */
        this.state = state;
    }

    /**
     * @returns { HistoryCommitId }
     */
    generateId() {
        // No need for secure random number.
        return Math.floor(Math.random() * Math.pow(2, 52)).toString();
    }
}
