from odoo import models, fields, api, _
from odoo.exceptions import UserError

class AccountMove(models.Model):
    _inherit = 'account.move'

    # --- FIELDS ---
    
    approval_line_ids = fields.One2many(
        'account.move.approval.line', 
        'move_id', 
        string='Approval Lines',
        readonly=True,
        copy=False,
    )
    
    next_approver_group_id = fields.Many2one(
        'res.groups', 
        string="Next Approver Group", 
        compute='_compute_next_approver_group',
        store=True,
        readonly=True,
    )

    is_fully_approved = fields.Boolean(
        string="Fully Approved", 
        compute='_compute_approval_status',
        store=True,
        copy=False,
    )
    is_approval_pending = fields.Boolean(
        string="Approval Pending",
        compute='_compute_approval_status',
        store=True,
        copy=False,
    )
    
    can_user_approve = fields.Boolean(
        string="Can Current User Approve",
        compute='_compute_can_user_approve',
        store=False,
    )

    approved_amount_total = fields.Monetary(
        string="Approved Amount Total",
        readonly=True,
        copy=False,
        currency_field='company_currency_id',
        help="The total amount of the bill at the time of approval request."
    )

    # --- COMPUTE METHODS ---

    @api.depends('approval_line_ids.status')
    def _compute_approval_status(self):
        for move in self:
            if not move.approval_line_ids:
                move.is_fully_approved = False
                move.is_approval_pending = False
                continue
            move.is_approval_pending = any(
                line.status == 'pending' for line in move.approval_line_ids
            )
            move.is_fully_approved = (
                not move.is_approval_pending and 
                bool(move.approval_line_ids) and
                all(line.status == 'approved' for line in move.approval_line_ids)
            )

    @api.depends('approval_line_ids.status')
    def _compute_next_approver_group(self):
        for move in self:
            pending_lines = move.approval_line_ids.filtered(
                lambda l: l.status == 'pending'
            ).sorted('level')
            if pending_lines:
                move.next_approver_group_id = pending_lines[0].approver_group_id
            else:
                move.next_approver_group_id = False

    @api.depends('next_approver_group_id', 'state', 'is_approval_pending')
    def _compute_can_user_approve(self):
        for move in self:
            if move.is_approval_pending and \
               move.next_approver_group_id and \
               self.env.user in move.next_approver_group_id.users:
                move.can_user_approve = True
            else:
                move.can_user_approve = False

    # --- BUTTON ACTIONS ---

    def action_request_approval(self):
        self.ensure_one()
        rules = self.env['bill.approval.rule'].search([
            ('minimum_amount', '<=', self.amount_total)
        ]).sorted('level')

        if not rules:
            return

        approval_lines_to_create = []
        for rule in rules:
            approval_lines_to_create.append((0, 0, {
                'rule_id': rule.id,
                'status': 'pending',
            }))
        
        self.write({
            'approval_line_ids': approval_lines_to_create,
            'approved_amount_total': self.amount_total 
        })

    def action_approve(self):
        self.ensure_one()
        current_approval_line = self.approval_line_ids.filtered(
            lambda l: l.status == 'pending' and 
                      self.env.user in l.approver_group_id.users
        ).sorted('level')
        if not current_approval_line:
            raise UserError(_("You are not the next approver."))
        current_approval_line[0].write({
            'status': 'approved',
            'approver_user_id': self.env.user.id,
            'approval_date': fields.Datetime.now(),
        })

    def action_reject(self):
        self.ensure_one()
        current_approval_line = self.approval_line_ids.filtered(
            lambda l: l.status == 'pending' and 
                      self.env.user in l.approver_group_id.users
        ).sorted('level')
        if not current_approval_line:
            raise UserError(_("You are not the next approver."))
        current_approval_line[0].write({
            'status': 'rejected',
            'approver_user_id': self.env.user.id,
            'approval_date': fields.Datetime.now(),
        })
        self.message_post(body=_(
            "Vendor Bill rejected by %s.", self.env.user.name
        ))

    # --- OVERRIDDEN ACTIONS ---

    def button_draft(self):
        res = super(AccountMove, self).button_draft()
        for move in self:
            # We only care about vendor bills
            if move.move_type == 'in_invoice':
                move.approval_line_ids.unlink()
                move.write({'approved_amount_total': 0.0})
        return res

    def button_cancel(self):
        res = super(AccountMove, self).button_cancel()
        for move in self:
            if move.move_type == 'in_invoice':
                move.approval_line_ids.unlink()
                move.write({'approved_amount_total': 0.0})
        return res

    def action_post(self):
        """
        *** THIS IS THE KEY FUNCTION ***
        Override the "Confirm" (Post) button for Vendor Bills.
        """
        for move in self:
            # Only apply logic to Vendor Bills in draft
            if move.move_type != 'in_invoice' or move.state != 'draft':
                continue

            rules_exist = self.env['bill.approval.rule'].search([
                ('minimum_amount', '<=', move.amount_total)
            ])
            
            if not rules_exist:
                continue 
            
            # --- Start Approval Checks ---
            if not move.approval_line_ids:
                raise UserError(_(
                    "This bill has a total of %s and must be submitted for approval. "
                    "Please click 'Request Approval'.",
                    move.amount_total
                ))
            
            if not move.currency_id.is_zero(move.amount_total - move.approved_amount_total):
                raise UserError(_(
                    "The bill total has changed since approval was requested.\n\n"
                    "Approved Total: %s\n"
                    "Current Total: %s\n\n"
                    "Please reset to draft and request approval again.",
                    move.approved_amount_total,
                    move.amount_total
                ))

            if move.is_approval_pending:
                raise UserError(_(
                    "This bill is still pending approval from: %s",
                    move.next_approver_group_id.name
                ))
                
            if any(line.status == 'rejected' for line in move.approval_line_ids):
                raise UserError(_(
                    "This bill was rejected. Please reset to draft "
                    "and request approval again."
                ))
            
            if not move.is_fully_approved:
                raise UserError(_("This bill is not fully approved."))
        
        # If all checks pass, call the original Odoo 'action_post'
        return super(AccountMove, self).action_post()