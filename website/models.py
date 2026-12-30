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

class ObjectType(enum.Enum):

    NONE_TYPE = 0
    USER_TYPE = 1
    ITEM_TYPE = 2
    

class OperationType(enum.Enum):

    def __init__(self, label, object_type):
        self._value_ = label
        self.object_type = object_type

    ADDED_USER = ("User was created", ObjectType.USER_TYPE)
    ADDED_USER_BY_ADMIN = ("User was added by admin", ObjectType.USER_TYPE)
    EDITED_USER = ("User was edited by admin", ObjectType.USER_TYPE)
    DELETED_USER = ("User was deleted by admin", ObjectType.USER_TYPE)

    SIGNED_IN = ("User signed in", ObjectType.NONE_TYPE)
    SIGNED_OUT = ("User signed out", ObjectType.NONE_TYPE)

    ADDED_ITEM = ("Item was added", ObjectType.ITEM_TYPE)
    EDITED_ITEM = ("Item was editted by its owner", ObjectType.ITEM_TYPE)
    EDITED_ITEM_BY_MODERATOR = ("Item was editited by moderator", ObjectType.ITEM_TYPE)
    CHANGED_ITEM_STATE = ("Item state was changed by its owner", ObjectType.ITEM_TYPE)
    CHANGED_ITEM_STATE_BY_MODERATOR = ("Item category was changed by moderator", ObjectType.ITEM_TYPE)
    DELETED_ITEM = ("Item was deleted by its owner", ObjectType.ITEM_TYPE)
    DELETED_ITEM_BY_MODERATOR = ("Item was deleted by moderator", ObjectType.ITEM_TYPE)

    ADDED_ADMIN = ("User was added to the admin list", ObjectType.USER_TYPE)
    PROMOTED_ADMIN = ("Admin was promoted", ObjectType.USER_TYPE)
    DEMOTED_ADMIN = ("Admin was demoted", ObjectType.USER_TYPE)
    DELETED_ADMIN = ("User was deleted from the admin list", ObjectType.USER_TYPE)


class Operation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    done_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    action_type = db.Column(db.Enum(OperationType, name="operation_type"), nullable=False)
    done_by_email = db.Column(db.String(150), default = "")
    done_by_id = db.Column(db.Integer, default = 0)
    done_on_id = db.Column(db.Integer, default = 0)
    done_on_name = db.Column(db.String(150), default = "")

    def get_done_on_object(self):
    
        if self.action_type.object_type == ObjectType.NONE_TYPE:
            return None

        if self.action_type.object_type == ObjectType.USER_TYPE:
            return User.query.filter(User.id==int(self.done_on_id)).one_or_none()

        if self.action_type.object_type == ObjectType.ITEM_TYPE:
            return Items.query.filter(Items.id==int(self.done_on_id)).one_or_none()

    def get_done_on(self):

        object = self.get_done_on_object()
        if object:
            if object.name:
                return object.name
            return "#"+str(object.id)

        if self.done_on_name:
            return self.done_on_name
        return "#"+str(self.done_on_id)