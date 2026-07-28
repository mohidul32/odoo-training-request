from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

MANAGER_GROUP = 'hr_training_request.group_training_manager_approver'
HR_GROUP = 'hr_training_request.group_training_hr_approver'


class HrTrainingRequest(models.Model):
    _name = 'hr.training.request'
    _description = 'Training Request'
    _order = 'create_date desc, id desc'
    _rec_name = 'course_name'

    # Data fields the requester may only change while the request is still a
    # draft. Enforced in write() so the rule also holds for XML-RPC and shell.
    DRAFT_ONLY_FIELDS = {
        'employee_id', 'course_name', 'training_provider',
        'start_date', 'end_date', 'cost', 'justification',
    }

    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        index=True,
        ondelete='restrict',
        default=lambda self: self.env.user.employee_id,
    )
    # Stored so that it can be used in the manager record rule domain:
    # a non-stored related field is not searchable.
    manager_id = fields.Many2one(
        'hr.employee',
        string='Manager',
        related='employee_id.parent_id',
        store=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='employee_id.company_id',
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        readonly=True,
    )
    course_name = fields.Char(string='Course Name', required=True)
    training_provider = fields.Char(string='Training Provider')
    start_date = fields.Date(string='Start Date')
    end_date = fields.Date(string='End Date')
    cost = fields.Monetary(string='Cost', currency_field='currency_id')
    justification = fields.Text(string='Justification')
    # groups= on the field itself: the ORM strips it from read() and write()
    # for anybody outside the group, so hiding it is not only a view concern.
    hr_notes = fields.Text(
        string='Internal HR Notes',
        groups=HR_GROUP,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('manager_approved', 'Manager Approved'),
            ('hr_approved', 'HR Approved'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        index=True,
    )
    is_own_request = fields.Boolean(
        string='Is Own Request',
        compute='_compute_is_own_request',
        help='Technical field driving the visibility of the owner-only buttons.',
    )

    @api.depends_context('uid')
    @api.depends('employee_id.user_id')
    def _compute_is_own_request(self):
        for request in self:
            request.is_own_request = request.employee_id.user_id == self.env.user

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for request in self:
            if request.start_date and request.end_date and request.end_date <= request.start_date:
                raise ValidationError(_(
                    "The end date must be after the start date for '%s'.",
                    request.course_name,
                ))

    # ------------------------------------------------------------------
    # Guards
    # ------------------------------------------------------------------
    def _ensure_state(self, allowed_states):
        for request in self:
            if request.state not in allowed_states:
                raise UserError(_(
                    "'%(course)s' is in the '%(state)s' status; this action is only "
                    "allowed from: %(allowed)s.",
                    course=request.course_name,
                    state=dict(self._fields['state'].selection)[request.state],
                    allowed=', '.join(allowed_states),
                ))

    def _ensure_owner(self):
        for request in self:
            if request.employee_id.user_id != self.env.user:
                raise AccessError(_(
                    "Only the employee the request belongs to can submit or cancel it."
                ))

    def _ensure_manager_approver(self):
        in_group = self.env.user.has_group(MANAGER_GROUP)
        for request in self:
            if not in_group and request.manager_id.user_id != self.env.user:
                raise AccessError(_(
                    "Only the employee's manager or a Training Manager Approver "
                    "can approve or reject at this stage."
                ))

    def _ensure_hr_approver(self):
        if not self.env.user.has_group(HR_GROUP):
            raise AccessError(_(
                "Only a Training HR Approver can give the final approval or rejection."
            ))

    def _set_state(self, new_state):
        """Single door through which `state` may be written.

        write() refuses any status change that does not carry this context key,
        so no illegal jump is possible from the UI, XML-RPC or the shell.
        """
        self.with_context(training_state_transition=True).write({'state': new_state})

    # ------------------------------------------------------------------
    # Workflow actions
    # ------------------------------------------------------------------
    def action_submit(self):
        self._ensure_owner()
        self._ensure_state(('draft',))
        for request in self:
            if request.cost < 0:
                raise ValidationError(_(
                    "The cost of '%s' cannot be negative.", request.course_name,
                ))
        self._set_state('submitted')

    def action_cancel(self):
        self._ensure_owner()
        self._ensure_state(('draft', 'submitted'))
        self._set_state('cancelled')

    def action_manager_approve(self):
        self._ensure_manager_approver()
        self._ensure_state(('submitted',))
        self._set_state('manager_approved')

    def action_manager_reject(self):
        self._ensure_manager_approver()
        self._ensure_state(('submitted',))
        self._set_state('rejected')

    def action_hr_approve(self):
        self._ensure_hr_approver()
        self._ensure_state(('manager_approved',))
        self._set_state('hr_approved')

    def action_hr_reject(self):
        self._ensure_hr_approver()
        self._ensure_state(('manager_approved',))
        self._set_state('rejected')

    # ------------------------------------------------------------------
    # ORM
    # ------------------------------------------------------------------
    def write(self, vals):
        if 'state' in vals and not self.env.context.get('training_state_transition'):
            raise UserError(_(
                "The status can only be changed through the workflow buttons."
            ))
        locked_fields = self.DRAFT_ONLY_FIELDS.intersection(vals)
        if locked_fields:
            for request in self:
                if request.state != 'draft':
                    raise UserError(_(
                        "%(fields)s can no longer be modified: the request has left "
                        "the Draft status.",
                        fields=', '.join(
                            self._fields[name].string for name in sorted(locked_fields)
                        ),
                    ))
        return super().write(vals)
