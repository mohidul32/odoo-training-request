from odoo import _, api, fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    training_request_count = fields.Integer(
        string='Training Requests',
        compute='_compute_training_request_count',
    )

    def _compute_training_request_count(self):
        # No sudo(): the count is deliberately computed with the reader's own
        # access rights, so it matches what the smart button will actually open.
        grouped = self.env['hr.training.request']._read_group(
            domain=[('employee_id', 'in', self.ids)],
            groupby=['employee_id'],
            aggregates=['__count'],
        )
        counts = {employee.id: count for employee, count in grouped}
        for employee in self:
            employee.training_request_count = counts.get(employee.id, 0)

    def action_open_training_requests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Training Requests'),
            'res_model': 'hr.training.request',
            'view_mode': 'list,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }
