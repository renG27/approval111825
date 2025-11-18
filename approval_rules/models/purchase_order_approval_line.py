from odoo import models, fields

class PurchaseOrderApprovalLine(models.Model):
    _name = 'purchase.order.approval.line'
    _description = 'Purchase Order Approval Line'
    _order = 'level'

    order_id = fields.Many2one('purchase.order', string="Purchase Order", required=True, ondelete='cascade')
    rule_id = fields.Many2one('approval.rule', string="Rule", required=True)
    
    # Copied from the rule for easy access
    level = fields.Integer(related='rule_id.level', store=True)
    approver_group_id = fields.Many2one(related='rule_id.approver_group_id', store=True)
    
    status = fields.Selection([
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], string="Status", default='pending', readonly=True)

    # Who actually clicked the button
    approver_user_id = fields.Many2one('res.users', string="Approved/Rejected by", readonly=True)

    # --- ADD THIS NEW FIELD ---
    approver_signature = fields.Image(
        string="Signature",
        related="approver_user_id.signature_image",
        store=False,
    )
    approval_date = fields.Datetime(string="Processed Date", readonly=True)