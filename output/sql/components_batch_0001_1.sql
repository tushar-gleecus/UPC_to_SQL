INSERT INTO components (component_name, component_type, parent_component, quantity, uom, component_weight, reusability_score, recyclability_score, repairability_score, material_recovery_routes, recommended_action, component_uuid, product_uuid)
VALUES ('External Casing', 'Metal', 'Chassis', 0.95, 'kg', NULL, '0.8', '0.95', '0.9', '["metal_recycle", "reuse"]', 'recycle', '7d240257-d074-478a-9ad4-b4dd7df282ad', 'e59e998f-61b9-415c-b039-1357bd942ac5');

INSERT INTO components (component_name, component_type, parent_component, quantity, uom, component_weight, reusability_score, recyclability_score, repairability_score, material_recovery_routes, recommended_action, component_uuid, product_uuid)
VALUES ('Main PCB Assembly', 'PCB', 'Electronics', 0.65, 'kg', NULL, '0.4', '0.7', '0.5', '["repair", "parts_harvest", "metal_recycle"]', 'repair', '4658dbd0-60dd-41c3-8040-e884054f4a32', 'e59e998f-61b9-415c-b039-1357bd942ac5');

INSERT INTO components (component_name, component_type, parent_component, quantity, uom, component_weight, reusability_score, recyclability_score, repairability_score, material_recovery_routes, recommended_action, component_uuid, product_uuid)
VALUES ('Terminal Blocks', 'Plastic/Metal', 'Connectors', 0.2, 'kg', NULL, '0.7', '0.4', '0.8', '["reuse", "plastic_recycle"]', 'reuse', '98696d89-d5b1-461a-a8da-e0040a762966', 'e59e998f-61b9-415c-b039-1357bd942ac5');