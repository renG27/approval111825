# -*- coding: utf-8 -*-
from odoo import models, fields

class Users(models.Model):
    _inherit = 'res.users'

    signature_image = fields.Image(string="Signature")