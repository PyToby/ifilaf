from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
#from sqlalchemy_imageattach.entity import Image, image_attachment
from datetime import datetime, timezone
import enum
from .extensions import db

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    name = db.Column(db.String(150), nullable=False)
    pfp = db.Column(db.String(300))
    is_admin = db.Column(db.Integer, default=0, nullable=False)
    firstname = db.Column(db.String(150), nullable=True)
    surname = db.Column(db.String(150), nullable=True)


    items = db.relationship('Items', backref='owner', lazy=True)
    #is_admin = db.Column(db.Boolean, default=False)

    def get_id(self):
        return str(self.id)

    def remove(self):
        db.session.delete(self)

    def get_role(self):
        if self.is_admin == 0:
            return 'User'
        elif self.is_admin == 1:
            return "Moderator"
        else:
            return "Admin"

    def get_short_role(self):
        return self.get_role()[:1].upper()

class Items(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.String(500), nullable=False)
    prize = db.Column(db.String(150), nullable=True)
    date = db.Column(db.DateTime, nullable=True, default=datetime.utcnow)
    category = db.Column(db.String(300)) #clothing, electronics, other...
    user_email = db.Column(db.String(150), db.ForeignKey('user.email'), nullable=False)
    type = db.Column(db.String(150), nullable=True) #I found or I lost
    state = db.Column(db.String(150), nullable=True) #Pending, Closed, Archived 
    location = db.Column(db.String(300), nullable=True) # found location
    current_location = db.Column(db.String(300), nullable=True) # where the item is now, only for found type
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)) #timestamp
    images = db.relationship('Image', backref='item', lazy=True)

class Image(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    pos = db.Column(db.Integer, nullable=False)
    image_path = db.Column(db.String(300), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey('items.id'), nullable=False)

class OperationType(enum.Enum):

    ADDED_USER = "User was created"
    ADDED_USER_BY_ADMIN = "User was added by admin"
    EDITED_USER = "User was edited by admin"
    DELETED_USER = "User was deleted by admin"

    SIGNED_IN = "User signed in"
    SIGNED_OUT = "User signed out"

    ADDED_ITEM = "Item was added"
    EDITED_ITEM = "Item was editted by its owner"
    EDITED_ITEM_BY_MODERATOR = "Item was editited by moderator"
    CHANGED_ITEM_STATE = "Item state was changed by its owner"
    CHANGED_ITEM_STATE_BY_MODERATOR = "Item category was changed by moderator"
    DELETED_ITEM = "Item was deleted by its owner"
    DELETED_ITEM_BY_MODERATOR = "Item was deleted by moderator"

    ADDED_ADMIN = "User was added to the admin list"
    PROMOTED_ADMIN = "Admin was promoted"
    DEMOTED_ADMIN = "Admin was demoted"
    DELETED_ADMIN = "User was deleted from the admin list"


class Operation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    done_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    action_type = db.Column(db.Enum(OperationType, name="operation_type"), nullable=False)
    done_by_email = db.Column(db.String(150), default = "")
    done_by_id = db.Column(db.Integer, default = 0)
    done_on_id = db.Column(db.Integer, default = 0)