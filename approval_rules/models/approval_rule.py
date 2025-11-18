from odoo import models, fields

class ApprovalRule(models.Model):
    _name = 'approval.rule'
    _description = 'Approval Rule'
    _order = 'level'

    name = fields.Char(required=True)
    level = fields.Integer(required=True, string="Approval Level")
    minimum_amount = fields.Float(required=True, string="Minimum Amount")
    
    # We link to 'res.groups' (Odoo's standard security groups)
    approver_group_id = fields.Many2one(
        'res.groups', 
        string="Approver Group", 
        required=True,
        domain="[('category_id.name', '!=', 'Hidden')]" # Helper to filter groups
    )

    _sql_constraints = [
        ('level_uniq', 'unique(level)', 'The approval level must be unique!'),
    ]