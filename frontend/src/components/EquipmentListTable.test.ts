import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import EquipmentListTable from "./EquipmentListTable.vue";
import type { EquipmentSummary } from "../types/equipment";

const items: EquipmentSummary[] = [
  {
    equipment_id: 1,
    factory_code: "H1",
    ef_code: "EF1",
    equipment_name: "TR1",
    voltage: 22900,
    operation_start_time: "2015-03-01",
    pof: 90,
    cof: 90,
    dof: 90,
    total_score: 90,
    status: "normal",
    last_diag_date: "2026-01-01",
  },
  {
    equipment_id: 2,
    factory_code: "K1",
    ef_code: "EF1",
    equipment_name: "BANK3",
    voltage: 154000,
    operation_start_time: "2008-11-01",
    pof: 22,
    cof: 36,
    dof: 14,
    total_score: 24.6,
    status: "replace",
    last_diag_date: "2026-01-01",
  },
];

describe("EquipmentListTable", () => {
  it("renders a row per item with its status label", () => {
    const wrapper = mount(EquipmentListTable, { props: { items, activeId: null } });
    expect(wrapper.text()).toContain("TR1");
    expect(wrapper.text()).toContain("BANK3");
    expect(wrapper.text()).toContain("정상");
    expect(wrapper.text()).toContain("즉시교체");
  });

  it("shows each row's equipment type name, falling back to the code", () => {
    const mixed = [items[0], { ...items[1], ef_code: "EF2" }];
    const wrapper = mount(EquipmentListTable, { props: { items: mixed, activeId: null, typeNames: { EF1: "변압기" } } });
    const typeCells = wrapper.findAll("tbody tr").map((row) => row.findAll("td")[1].text());
    expect(typeCells).toEqual(["변압기", "EF2"]);
  });

  it("shows the operation month instead of voltage (Stage 10-0)", () => {
    const wrapper = mount(EquipmentListTable, { props: { items, activeId: null } });
    expect(wrapper.findAll("thead th").map((th) => th.text())).toContain("가동년월");
    expect(wrapper.findAll("tbody tr")[0].findAll("td")[3].text()).toBe("2015-03");
    expect(wrapper.text()).not.toContain("22,900V");
  });

  it("emits select with the equipment id when a row is clicked", async () => {
    const wrapper = mount(EquipmentListTable, { props: { items, activeId: null } });
    await wrapper.findAll("tbody tr")[1].trigger("click");
    expect(wrapper.emitted("select")?.[0]).toEqual([2]);
  });

  it("marks the column of the current sort field (2026-12-08)", () => {
    const wrapper = mount(EquipmentListTable, { props: { items, activeId: null, sortField: "dof" } });
    expect(wrapper.findAll("th.sorted").map((th) => th.text())).toEqual(["DOF"]);
    expect(wrapper.findAll("td.sorted")).toHaveLength(items.length);
  });
});
