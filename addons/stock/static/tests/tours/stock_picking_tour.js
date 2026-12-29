import { registry } from "@web/core/registry";

const checkTableStructure = (lines = [], total, options = {}) => {
    let trigger = ".modal-content .o_list_table";
    lines.forEach((line, i) => {
        trigger += `:has(.o_data_row:eq(${i}):has([name=quant_id]:contains(${line.quant_id})):has([name=quantity]:contains(${line.quantity})))`
    });
    trigger += `:has(.o_list_number:contains(${total}))`;
    return [
        {
            content: "Click on list number to blur before to check table structure",
            trigger: `.modal-content .o_list_footer .o_list_number:contains(${total})`,
            async run({ click }) {
                // Need to wait that the onchange rpc is done. If we click too fast elsewhere,
                // that triggers a "search_read" which restores the previous values in table ...
                await new Promise((r) => setTimeout(r, 500));
                await click();
            },
        },
        {
            content: "Check table structure",
            trigger,
            ...options,
        },
    ];
};

registry.category("web_tour.tours").add("test_add_new_line_in_detailled_op", {
    steps: () => [
        {
            trigger: ".o_list_view.o_field_x2many .o_data_row button[name='action_show_details']",
            run: "click",
        },
        {
            trigger: ".modal-content",
        },
        {
            trigger: ".modal-content .o_field_x2many_list_row_add > button",
            run: "click",
        },
        {
            content: "Pick LOT001 to create a move line with a quantity of 0.00",
            trigger: ".o_data_row .o_data_cell[name=lot_id]:contains(LOT001)",
            run: "click",
        },
        {
            content: "check that the move contains three lines",
            trigger:
                ".modal-content:has(.modal-header .modal-title:contains(Detailed Operations)) .o_data_row:nth-child(3)",
        },
        {
            content: "Check that the first line is associated with LOT001 for a quantity of 0.00",
            trigger:
                ".modal-content .o_data_row:has(.o_field_pick_from input:value(WH/Stock - LOT001)):has(.o_field_float[name=quantity] input:value(0.00))",
        },
        {
            trigger: ".modal-content .o_field_x2many_list_row_add > button",
            run: "click",
        },
        {
            content: "LOT001 should not appear as it is not available",
            trigger: ".modal-header .modal-title:contains(Add line: Product Lot)",
        },
        {
            content: "Check the count of available quants",
            trigger: ".modal:has(.o_data_row .o_data_cell[name=lot_id]:count(2))",
        },
        {
            content: "LOT001 shoudld not be displayed as unavailable.",
            trigger: ".modal:not(:has(.o_data_row .o_data_cell[name=lot_id]:contains(LOT001)))",
        },
        {
            content: "Cancel the move line creation",
            trigger: ".modal-header:has(.modal-title:contains(Add line: Product Lot)) .btn-close",
            run: "click",
        },
        {
            content: "Remove the newly created line",
            trigger:
                ".modal-content .o_data_row:has(.o_field_pick_from input:value(WH/Stock - LOT001)):has(.o_field_float[name=quantity] input:value(0.00)) .o_list_record_remove",
            run: "click",
        },
        {
            content: "check that the move contains two lines",
            trigger:
                ".modal-content:has(.modal-header .modal-title:contains(Detailed Operations)):not(:has(.o_data_row:nth-child(3)))",
        },
        {
            content: "Check that the first line is associated with LOT001",
            trigger:
                ".modal-content .o_data_row:nth-child(1):has(.o_field_pick_from:contains(WH/Stock - LOT001))",
        },
        {
            content: "Check that the second line is associated with LOT002",
            trigger:
                ".modal-content .o_data_row:nth-child(2):has(.o_field_pick_from:contains(WH/Stock - LOT002))",
        },
        {
            content: "Modify the quant associated to the second line to fully use LOT003",
            trigger: ".modal-content .o_data_row:nth-child(2) .o_field_pick_from",
            run: "click",
        },
        {
            trigger: ".modal-content .o_data_row:nth-child(2) .o_field_pick_from input",
            run: "edit LOT003",
        },
        {
            trigger: ".dropdown-item:contains(LOT003)",
            run: "click",
        },
        {
            content: "Modify the quantity of the first line from 10 to 8",
            trigger: ".modal-content .o_data_row:nth-child(1) .o_data_cell[name=quantity]",
            run: "click",
        },
        {
            trigger: ".modal-content .o_data_row:nth-child(1) .o_field_widget[name=quantity] input",
            run: "edit 8 && press Tab",
        },
        ...checkTableStructure(
            [
                { quant_id: "WH/Stock - LOT001", quantity: "8.00" },
                { quant_id: "WH/Stock - LOT003", quantity: "10.00" },
            ],
            18
        ),
        {
            trigger: ".modal-content .o_field_x2many_list_row_add > button:contains(add a line)",
            run: "click",
        },
        {
            content: "Check the 'Add line' modal is opened",
            trigger: ".modal-header .modal-title:contains(Add line: Product Lot)",
        },
        {
            content: "Check the count of available quants",
            trigger: ".modal:has(.o_data_row .o_data_cell[name=lot_id]:count(2))",
        },
        {
            content: "LOT003 shoudld not be displayed as unavailable.",
            trigger: ".modal:not(:has(.o_data_row .o_data_cell[name=lot_id]:contains(LOT003)))",
        },
        {
            content: "Pick LOT001 to create a move line with a quantity of 2.00",
            trigger: ".o_data_row .o_data_cell[name=lot_id]:contains(LOT001)",
            run: "click",
        },
        {
            content: "Verify the modal is closed",
            trigger: "body:not(:has(.modal-title:contains(Add line: Product Lot)))",
        },
        {
            content: "Check the new line is in table",
            trigger:
                ".modal .o_list_table:has([name=quant_id] input:value(WH/Stock - LOT001)):has([name=quantity] input:value(2.00))",
        },
        ...checkTableStructure(
            [
                { quant_id: "WH/Stock - LOT001", quantity: "2.00" },
                { quant_id: "WH/Stock - LOT001", quantity: "8.00" },
                { quant_id: "WH/Stock - LOT003", quantity: "10.00" },
            ],
            20
        ),
        {
            content: "Modify the quant associated to the third line to use LOT002",
            trigger:
                ".modal-content .o_data_row:has(.o_field_pick_from:contains(WH/Stock - LOT003)) .o_field_pick_from",
            run: "click",
        },
        {
            trigger: ".modal-content .o_data_row .o_field_pick_from input:value(WH/Stock - LOT003)",
            run: "edit LOT002",
        },
        {
            trigger: ".dropdown-item:contains(LOT002)",
            run: "click",
        },
        ...checkTableStructure(
            [
                { quant_id: "WH/Stock - LOT001", quantity: "2.00" },
                { quant_id: "WH/Stock - LOT001", quantity: "8.00" },
                { quant_id: "WH/Stock - LOT002", quantity: "10.00" },
            ],
            20
        ),
        {
            content: "Modify the quantity of the LOT002 line to 15",
            trigger:
                ".modal-content .o_data_row:has(.o_field_pick_from:contains(LOT002)) .o_data_cell[name=quantity]",
            run: "click",
        },
        {
            trigger:
                ".modal-content .o_data_row:has(.o_field_pick_from input:value(WH/Stock - LOT002)) .o_data_cell[name=quantity] input",
            run: "edit 15 && click body",
        },
        ...checkTableStructure(
            [
                { quant_id: "WH/Stock - LOT001", quantity: "2.00" },
                { quant_id: "WH/Stock - LOT001", quantity: "8.00" },
                { quant_id: "WH/Stock - LOT002", quantity: "15.00" },
            ],
            25
        ),
        {
            content: "Remove the LOT001 line with a quantity of 8.00",
            trigger:
                ".o_data_row:has(.o_data_cell[name=quantity]:contains(8.00)) .o_list_record_remove",
            run: "click",
        },
        ...checkTableStructure(
            [
                { quant_id: "WH/Stock - LOT001", quantity: "2.00" },
                { quant_id: "WH/Stock - LOT002", quantity: "15.00" },
            ],
            17
        ),
        {
            trigger: ".modal-content .o_field_x2many_list_row_add > button:contains(add a line)",
            run: "click",
        },
        {
            content: "Check the count of available quants",
            trigger: ".modal:has(.o_data_row .o_data_cell[name=lot_id]:count(2))",
        },
        {
            content: "LOT002 shoudld not be displayed as unavailable.",
            trigger: ".modal:not(:has(.o_data_row .o_data_cell[name=lot_id]:contains(LOT002)))",
        },
        {
            content: "Pick LOT001 to create move line to fullfill the demand of 3",
            trigger: ".o_data_row .o_data_cell[name=lot_id]:contains(LOT001)",
            run: "click",
        },
        {
            trigger:
                ".modal .o_list_table:has([name=quant_id] input:value(WH/Stock - LOT001)):has([name=quantity] input:value(3.00))",
        },
        {
            trigger: ".modal-content .o_list_number:contains(20.00)",
        },
        ...checkTableStructure(
            [
                { quant_id: "WH/Stock - LOT001", quantity: "2.00" },
                { quant_id: "WH/Stock - LOT001", quantity: "3.00" },
                { quant_id: "WH/Stock - LOT002", quantity: "15.00" },
            ],
            20
        ),
        {
            trigger: ".modal-content .o_form_button_save",
            run: "click",
        },
        {
            trigger: ".o_list_view.o_field_x2many .o_data_row button[name='action_show_details']",
            run: "click",
        },
        {
            content: "Check final state: LOT001 2.00 is present",
            trigger:
                ".modal-content .o_data_row:has(.o_field_pick_from:contains(LOT001)) .o_data_cell[name=quantity]:contains(2.00)",
        },
        {
            content: "Check final state: LOT001 3.00 is present",
            trigger:
                ".modal-content .o_data_row:has(.o_field_pick_from:contains(LOT001)) .o_data_cell[name=quantity]:contains(3.00)",
        },
        {
            content: "Check final state: LOT002 15.00 is present",
            trigger:
                ".modal-content .o_data_row:has(.o_field_pick_from:contains(LOT002)) .o_data_cell[name=quantity]:contains(15.00)",
        },
    ],
});
