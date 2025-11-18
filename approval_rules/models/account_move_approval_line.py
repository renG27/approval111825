from odoo import models, fields

class AccountMoveApprovalLine(models.Model):
    _name = 'account.move.approval.line'
    _description = 'Account Move Approval Line'
    _order = 'level'

    move_id = fields.Many2one('account.move', string="Vendor Bill", required=True, ondelete='cascade')
    rule_id = fields.Many2one('bill.approval.rule', string="Rule", required=True)
    
    level = fields.Integer(related='rule_id.level', store=True)
    approver_group_id = fields.Many2one(related='rule_id.approver_group_id', store=True)
    
    status = fields.Selection([
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], string="Status", default='pending', readonly=True)

    approver_user_id = fields.Many2one('res.users', string="Approved/Rejected by", readonly=True)
        # --- ADD THIS NEW FIELD ---
    approver_signature = fields.Image(
        string="Signature",
        related="approver_user_id.signature_image",
        store=False,
    )
    approval_date = fields.Datetime(string="Processed Date", readonly=True)