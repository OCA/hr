// Copyright 2026 Heliconia Solutions Pvt. Ltd. (https://www.heliconia.io)
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import {HrJobHierarchyRenderer} from "./hr_job_hierarchy_renderer.esm";
import {hierarchyView} from "@web_hierarchy/hierarchy_view";
import {registry} from "@web/core/registry";

export const hrJobHierarchyView = {
    ...hierarchyView,
    Renderer: HrJobHierarchyRenderer,
};

registry.category("views").add("hr_job_hierarchy", hrJobHierarchyView);
