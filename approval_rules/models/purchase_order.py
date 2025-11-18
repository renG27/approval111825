from odoo import models, fields, api, _
from odoo.exceptions import UserError

class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    # --- FIELDS ---
    
    approval_line_ids = fields.One2many(
        'purchase.order.approval.line', 
        'order_id', 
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
        store=False, # Dynamic per user
    )

    # *** NEW FIELD ***
    approved_amount_total = fields.Monetary(
        string="Approved Amount Total",
        readonly=True,
        copy=False,
        help="The total amount of the order at the time of approval request."
    )
    approval_status = fields.Char(
        string="Approval Status",
        compute='_compute_approval_status',
        store=True,
    )

    # --- COMPUTE METHODS ---

    @api.depends('approval_line_ids.status')
    def _compute_approval_status(self):
        for order in self:
            if not order.approval_line_ids:
                order.is_fully_approved = False
                order.is_approval_pending = False
                order.approval_status = 'Not Requested'
                continue

            order.is_approval_pending = any(
                line.status == 'pending' for line in order.approval_line_ids
            )
            order.is_fully_approved = (
                not order.is_approval_pending and 
                bool(order.approval_line_ids) and
                all(line.status == 'approved' for line in order.approval_line_ids)
            )

            # --- LOGIKA UNTUK FIELD BARU ---
            if any(line.status == 'rejected' for line in order.approval_line_ids):
                order.approval_status = 'Rejected'
            elif order.is_fully_approved:
                order.approval_status = 'Fully Approved'
            elif order.is_approval_pending:
                # Jika ada yg pending, cek apakah sudah ada yg approve
                if any(line.status == 'approved' for line in order.approval_line_ids):
                    order.approval_status = 'Partially Approved'
                else:
                    order.approval_status = 'Waiting Approval'
            else:
                # Jika tidak ada yg 'rejected' atau 'pending' dan tidak 'fully_approved'
                # (misal: semua masih 'draft' / 'not requested')
                order.approval_status = 'Not Requested'

    @api.depends('approval_line_ids.status')
    def _compute_next_approver_group(self):
        # (This function is unchanged)
        for order in self:
            pending_lines = order.approval_line_ids.filtered(
                lambda l: l.status == 'pending'
            ).sorted('level')
            if pending_lines:
                order.next_approver_group_id = pending_lines[0].approver_group_id
            else:
                order.next_approver_group_id = False

    @api.depends('next_approver_group_id', 'state', 'is_approval_pending')
    def _compute_can_user_approve(self):
        # (Slight tweak to depend on is_approval_pending)
        for order in self:
            if order.is_approval_pending and \
               order.next_approver_group_id and \
               self.env.user in order.next_approver_group_id.users:
                order.can_user_approve = True
            else:
                order.can_user_approve = False

    # --- BUTTON ACTIONS ---

    # *** UPDATED FUNCTION ***
    def action_request_approval(self):
        self.ensure_one()
        rules = self.env['approval.rule'].search([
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
        
        # *** NEW LOGIC: Snapshot the total amount ***
        self.write({
            'approval_line_ids': approval_lines_to_create,
            'approved_amount_total': self.amount_total 
        })

    def action_approve(self):
        # (This function is unchanged)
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
        # (This function is unchanged)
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
            "Purchase Order rejected by %s.", self.env.user.name
        ))

    # --- OVERRIDDEN ACTIONS ---

    # *** UPDATED FUNCTION ***
    def button_draft(self):
        res = super(PurchaseOrder, self).button_draft()
        for order in self:
            order.approval_line_ids.unlink()
            # *** NEW LOGIC: Reset the snapshot ***
            order.write({'approved_amount_total': 0.0})
        return res

    # *** UPDATED FUNCTION ***
    def button_cancel(self):
        res = super(PurchaseOrder, self).button_cancel()
        for order in self:
            order.approval_line_ids.unlink()
            # *** NEW LOGIC: Reset the snapshot ***
            order.write({'approved_amount_total': 0.0})
        return res

    # *** UPDATED FUNCTION ***
    def button_confirm(self):
        for order in self:
            # Check if any rules exist for this amount
            rules_exist = self.env['approval.rule'].search([
                ('minimum_amount', '<=', order.amount_total)
            ])
            
            if not rules_exist:
                # No rules apply (e.g., total is too low), let it confirm.
                continue 
            
            # --- Start Approval Checks ---
            
            # 1. Check if approval was requested
            if not order.approval_line_ids:
                raise UserError(_(
                    "This order has a total of %s and must be submitted for approval. "
                    "Please click 'Request Approval'.",
                    order.amount_total
                ))
            
            # 2. *** NEW CHECK: Verify the total hasn't changed ***
            # Use currency.is_zero() for safe monetary comparison
            if not order.currency_id.is_zero(order.amount_total - order.approved_amount_total):
                raise UserError(_(
                    "The order total has changed since approval was requested.\n\n"
                    "Approved Total: %s\n"
                    "Current Total: %s\n\n"
                    "Please set to draft (RFQ) and request approval again.",
                    order.approved_amount_total,
                    order.amount_total
                ))

            # 3. Check if it's still pending
            if order.is_approval_pending:
                raise UserError(_(
                    "This order is still pending approval from: %s",
                    order.next_approver_group_id.name
                ))
                
            # 4. Check if it was rejected
            if any(line.status == 'rejected' for line in order.approval_line_ids):
                raise UserError(_(
                    "This order was rejected. Please reset to draft (RFQ) "
                    "and request approval again."
                ))
            
            # 5. Check if it's fully approved
            if not order.is_fully_approved:
                raise UserError(_("This order is not fully approved."))
        
        # If all checks pass, call the original Odoo 'button_confirm'
        return super(PurchaseOrder, self).button_confirm()