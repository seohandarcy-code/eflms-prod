import { describe, expect, it } from "vitest";
import type { EquipmentSummary } from "../types/equipment";
import { dirLabel, sortEquipment, sortLabel } from "./equipmentSort";

const item = (name: string, pof: number, cof: number, dof: number, total: number): EquipmentSummary => ({
  equipment_id: name.length,
  factory_code: "H1",
  ef_code: "EF1",
  equipment_name: name,
  voltage: 22900,
  operation_start_time: "2015-03-01",
  pof,
  cof,
  dof,
  total_score: total,
  status: "normal",
  last_diag_date: "2026-01-01",
});

const list = [item("BANK3", 40, 80, 70, 60), item("BANK1", 70, 50, 90, 70), item("BANK2", 40, 90, 60, 55), item("BANK10", 90, 70, 50, 80)];
const names = (l: EquipmentSummary[]) => l.map((i) => i.equipment_name);

describe("sortEquipment", () => {
  it("sorts by each axis both ways", () => {
    expect(names(sortEquipment(list, "cof", "asc"))).toEqual(["BANK1", "BANK10", "BANK3", "BANK2"]);
    expect(names(sortEquipment(list, "cof", "desc"))).toEqual(["BANK2", "BANK3", "BANK10", "BANK1"]);
    expect(names(sortEquipment(list, "dof", "asc"))).toEqual(["BANK10", "BANK2", "BANK3", "BANK1"]);
    expect(names(sortEquipment(list, "total_score", "desc"))).toEqual(["BANK10", "BANK1", "BANK3", "BANK2"]);
    expect(names(sortEquipment(list, "equipment_name", "asc"))).toEqual(["BANK1", "BANK10", "BANK2", "BANK3"]);
  });

  it("breaks ties by total score then name, in both directions", () => {
    // POF 40이 둘(BANK3 종합 60, BANK2 종합 55) — 방향과 상관없이 종합점수 낮은 BANK2가 먼저
    expect(names(sortEquipment(list, "pof", "asc")).slice(0, 2)).toEqual(["BANK2", "BANK3"]);
    expect(names(sortEquipment(list, "pof", "desc")).slice(2)).toEqual(["BANK2", "BANK3"]);
  });

  it("does not change the input list", () => {
    const before = names(list);
    sortEquipment(list, "pof", "desc");
    expect(names(list)).toEqual(before);
  });

  it("labels", () => {
    expect(sortLabel("pof", "asc")).toBe("POF(설비상태) 낮은순");
    expect(sortLabel("total_score", "desc")).toBe("종합점수 높은순");
    expect(dirLabel("equipment_name", "desc")).toBe("내림차순");
  });
});
