from datetime import datetime, timezone
from flask import Blueprint, render_template, request, redirect, url_for, abort, session, get_template_attribute, flash
from flask_login import current_user, login_required
from .models import Items, Image, User, Operation, OperationType, ObjectType
from .extensions import db, storage
import uuid
from sqlalchemy import String, cast, exists, or_

view = Blueprint('view', __name__)

CATEGORIES = ['Electronics', 'Clothing', 'Other']
ITEMS_PER_ITERATION = 10
FILTERS=['All', 'Mine', 'Lost', 'Found', 'Archived']



def categories_for(item):
    """
    Category choices for the form, keeping a custom value selectable.
    """
    if item.category and item.category not in CATEGORIES:
        return CATEGORIES + [item.category]
    return CATEGORIES


def can_edit_item(item):
    """
    Only the owner or an admin or a moderator may edit an item.
    """
    return current_user.is_authenticated and (
        current_user.email == item.user_email or current_user.is_admin
    )


def parse_date(value):
    """
    Parse a <input type="datetime-local"> value. Returns (datetime|None, error).
    """
    if not value:
        return None, False
    try:
        return datetime.fromisoformat(value), False
    except ValueError:
        return None, True

def find_users_query(searched_string):
    """
    Find users by email or name.
    """
    query = User.query
    if searched_string:
        query = query.filter(User.email.ilike(f"%{searched_string}%") | User.name.ilike(f"%{searched_string}%")).order_by(User.surname)
    return query

def get_next_items(list, position=0):

    "returns next items from the list, format: list_part, more_available (bool), position "

    if position>=len(list):
        return None, False, position
    result = []
    start_position = position
    while (position-start_position)<ITEMS_PER_ITERATION:
        result.append(list[position])
        position+=1
        if position>=len(list):
            return result,False,position
    return result,True,position

def get_objects_from_ids(object_class,ids,query=None):
    if query is None:
        query = object_class.query

    if ids is None or len(ids)==0:
        return []

    objects = query.filter(object_class.id.in_(ids)).all()
    objects_by_id = {obj.id: obj for obj in objects}
    return [objects_by_id[obj_id] for obj_id in ids if obj_id in objects_by_id]

def get_ids_from_query(object_class,query = None):

    if query == None:
        query = object_class.query

    return [ids[0] for ids in query.with_entities(object_class.id).all()]

def email_exists_in_db(email, user_id = None):

    if user_id == None:
        found_collision = db.session.query(exists().where(User.email==email)).scalar()
    else:
        found_collision = db.session.query(exists().where(User.email==email, User.id!=user_id)).scalar()

    if found_collision:
        flash("E-mail is already used. Enter a unique e-mail")

    return found_collision

def verify_email_form(email):
    if ( "@" in email and "." in email):
        return True
    flash("Invalid e-mail form. Enter an existing email")
    return False

def log_operation(action_type:OperationType, done_on_object:User|Items=None):
    operation = Operation()

    operation.action_type = action_type

    if current_user.is_authenticated:
        operation.done_by_email = current_user.email
        operation.done_by_id = current_user.id

    if done_on_object:
        operation.done_on_id = done_on_object.id
        operation.done_on_name = done_on_object.name

    db.session.add(operation)
    db.session.commit()

    return True

@view.route('/')
def home():
    """
    The function returning the homepage for everyone and deciding whether to display a logged in version or not.
    """
    filter_type = request.args.get('filter')
    if filter_type is None or filter_type == 'all':
        items = Items.query
    elif filter_type in ['lost', 'found']:
        items = Items.query.filter_by(type=filter_type)
    elif filter_type == 'archived':
        items = Items.query.filter_by(state='archived')
    elif filter_type == 'mine':
        items = Items.query.filter_by(user_email=current_user.email)

    items = items.order_by(Items.created_at.desc()).all()

    if current_user.is_authenticated:
        print(f'Current user: {current_user.is_authenticated}')
        return render_template('home.html', current_user=current_user, name=current_user.name, items=items, filters=['All', 'Mine', 'Lost', 'Found', 'Archived'])
    return render_template('home.html', current_user=False, items=items, filters=FILTERS)

ALLOWED_EXTENSIONS = ['png', 'jpg', 'webp', 'jpeg']
def allowed_extensions(file: str) -> bool: 
    """
    A function to determine if a file extension is allowed.

    :param file: Takes the file name.
    :return: True or False
    """
    if file.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS:
        return True
    return False

def save_photos(files) -> list:
    """
    A function used by /add-item to save images to a db bucket.
    
    :param files: Takes the file objects requested from the html form.
    :return: A list of file names to then save to a db table seperately
    """
    saved = []
    for f in files:
        if not f or not f.filename:
            continue
        if not allowed_extensions(f.filename):
            continue

        # Picking a random name to avoid problems because I hate users...
        ext = f.filename.rsplit(".", 1)[1].lower()
        path = f"uploads/{uuid.uuid4().hex}.{ext}" # The whole path in the specific bucket

        storage.bucket.upload(path=path, file=f.read(), file_options={"content-type": f.mimetype})
        saved.append(path)
    return saved


@view.route('/add-item', methods=['GET', 'POST'])
@login_required
def add_item():
    """
    The route to add a new item to the database by an authenticated user, hence the @login_required decorator..
    """
    if request.method == 'POST':
        type = request.form.get('type')
        name = request.form.get('name')
        description = request.form.get('description')
        category = request.form.get('category')
        image_paths = save_photos(request.files.getlist("photo"))
        location = request.form.get('location')
        date = request.form.get('date')
        prize = request.form.get('prize')

        if type == 'found':
            current_location = request.form.get('current_location')

            new_item = Items(
                name=name,
                description=description,
                type=type,
                state='pending',
                prize=prize,
                date=date,
                location=location,
                current_location=current_location,
                category=category,
                user_email=current_user.email,
            )
        else:
            new_item = Items(
                name=name,
                description=description,
                type=type,
                state='pending',
                prize=prize,
                date=date,
                location=location,
                category=category,
                user_email=current_user.email,
            )

        db.session.add(new_item)
        db.session.flush() # to add new_item in order to then retrieve its id given by the db 

        for i, image in enumerate(image_paths):
            db.session.add(Image(
                pos=i,
                image_path=image,
                item_id=new_item.id,
            ))

        db.session.commit()
        
        return redirect(url_for("view.home"))
    return render_template('item_add.html', categories=CATEGORIES)


@view.route("/item/<int:item_id>", methods=['GET', 'POST'])
def display_item_detail(item_id):
    """
    Route to display a specific item detail page.

    Owners and admins can edit the item in place: the page renders the same
    item_detail.html, with editable fields instead of plain values. The form
    posts back to this same URL.

    :param item_id: the item id
    :return: the rendered detail page
    """
    item = Items.query.filter_by(id=item_id).first()

    if item is None:
        abort(404)

    editable = can_edit_item(item)
    values = None
    errors = None

    if request.method == 'POST':
        if not editable:
            abort(403)

        values = request.form.to_dict()
        errors = {}

        name = (values.get('name') or '').strip()
        location = (values.get('location') or '').strip()
        type = values.get('type') if values.get('type') in ('lost', 'found') else 'lost'
        date, date_invalid = parse_date(values.get('date'))

        if not name:
            errors['name'] = 'Give the item a name.'
        if not location:
            errors['location'] = 'Add where it was lost or found.'
        if date_invalid:
            errors['date'] = 'Enter a valid date and time.'

        if not errors:
            item.name = name
            item.type = type
            item.category = values.get('category') or None
            item.description = values.get('description') or ''
            item.location = location
            item.date = date
            item.prize = values.get('prize') or None
            item.current_location = (
                values.get('current_location') or None if type == 'found' else None
            )

            db.session.commit()
            return redirect(
                url_for('view.display_item_detail', item_id=item.id, saved=1)
            )
    markas = request.args.get('markas')
    print(markas)
    if markas:
        item.state = markas
        db.session.commit()
        return redirect(url_for('view.display_item_detail', item_id=item.id))

    saved = request.args.get('saved') == '1'

    photos = Image.query.filter_by(item_id=item.id).all()
    urls = []
    for photo in photos:
        urls.append(storage.bucket.get_public_url(photo.image_path))

    return render_template(
        "item_detail.html",
        current_user=current_user,
        item=item,
        item_id=item.id,
        editing=editable and (request.method == 'POST' or request.args.get('edit') == '1'),
        can_edit=editable,
        categories=categories_for(item),
        values=values,
        errors=errors,
        submit_label='Save changes',
        show_contact=current_user.is_authenticated,
        flash_success='Changes saved.' if saved else None,
        photos=urls if len(urls) > 1 else [],
        photo=urls[0] if len(urls) == 1 else []
    )

@view.route("/administration/admins")
@login_required
def display_admins():
    """
    Route to display the administration page for editing admin accounts
    """
    if current_user.is_admin < 2:
        abort(403)

    query = User.query.filter(User.is_admin > 0).order_by(User.surname)

    admin_ids = get_ids_from_query(User,query)

    session["list_items"] = admin_ids

    current_iteration_ids, more_items_available, session["position"] = get_next_items(admin_ids)

    admins = get_objects_from_ids(User,current_iteration_ids)

    return render_template('administration/admins/administrators.html', current_user=current_user, admins=admins, search_query='', more_items_available=more_items_available)

@view.route("/administration")
@login_required
def display_administration():

    if current_user.is_admin < 2:
        abort(403)

    return render_template('administration/administration.html', current_user=current_user)

@view.route("/administration/admins/load_more_admins")
@login_required
def load_more_admins():

    if current_user.is_admin < 2:
        abort(403)

    current_iteration_ids, more_items_available, session["position"] = get_next_items(session.get("list_items"), session.get("position"))

    admins = get_objects_from_ids(User,current_iteration_ids)

    return render_template('components/administration/admins/admin_list.html',admins=admins, more_items_available=more_items_available)

@view.route("/administration/admins/search_admins")
@login_required
def search_admins():
    """
    Route to search for administrators by email or name.
    """
    if current_user.is_admin < 2:
        abort(403)

    query = request.args.get("search_for_admins", "")

    users = find_users_query(query)
    admins = users.filter(User.is_admin > 0).all()
    return render_template('components/administration/admins/admin_list.html', current_user=current_user, admins=admins, search_query=query)

@view.route("/administration/admins/add_admin/search_non_admins")
@login_required
def search_non_admins():
    """
    Route to search for users by email or name.
    """
    if current_user.is_admin < 2:
        abort(403)

    query = request.args.get("search_for_users", "")

    user_ids = find_users_query(query).filter(User.is_admin == 0).with_entities(User.id).all()
    user_ids = [user_id[0] for user_id in user_ids]

    session["list_items"] = user_ids
    
    current_iteration_ids, more_items_available, position = get_next_items(user_ids)
    
    session["position"] = position

    current_iteration_users = get_objects_from_ids(User,current_iteration_ids)

    return render_template('components/administration/admins/add_admin/add_admin_list.html', current_user=current_user, users=current_iteration_users, more_items_available=more_items_available,search_query='')
    
@view.route("/administration/admins/delete_admin/<int:user_id>", methods=["DELETE"])
@login_required
def delete_admin(user_id):
    """
    Route to delete an admin account from the database
    """
    if current_user.is_admin < 2:
        abort(403)

    user = User.query.get(user_id)
    if user is None or not user.is_admin:
        abort(404)

    user.is_admin = 0
    db.session.commit()

    log_operation(OperationType.DELETED_ADMIN,user)

    return "", 200

@view.route("/administration/admins/add_admin/")
@login_required
def display_add_admin():

    if current_user.is_admin < 2:
        abort(403)

    user_query = User.query.filter(User.is_admin == 0).order_by(User.surname)

    user_ids = get_ids_from_query(User,user_query) #gets ids of all users that are not admins

    session["list_items"] = user_ids

    current_iteration_ids, more_items_available, position = get_next_items(user_ids)

    session["position"] = position

    current_iteration_users = get_objects_from_ids(User,current_iteration_ids)

    return render_template('administration/admins/add_administrators/add_admin.html', current_user=current_user, users=current_iteration_users, more_items_available=more_items_available,search_query='')

@view.route("/administration/admins/load_more_users")
@login_required
def admins_load_more_users():

    if current_user.is_admin < 2:
        abort(403)

    current_iteration_ids, more_items_available, position = get_next_items(session.get("list_items"), session.get("position"))

    session["position"] = position

    current_iteration_users = get_objects_from_ids(User,current_iteration_ids)

    return render_template('components/administration/admins/add_admin/add_admin_list.html',users=current_iteration_users, more_items_available=more_items_available)

@view.route("/administration/admins/add_admin/<int:user_id>", methods=["PATCH"])
@login_required
def add_admin(user_id):
    """
    Route to add an admin account to the database
    """
    if current_user.is_admin < 2:
        abort(403)

    user = User.query.get(user_id)
    if user is None or user.is_admin:
        abort(404)

    user.is_admin = 1
    db.session.commit()

    log_operation(OperationType.ADDED_ADMIN,user)

    return "", 200

@view.route("administration/edit_admin/<int:user_id>/promote", methods=["PATCH"])
@login_required
def promote_admin(user_id):
    """
    Route to promote an admin account to a moderator or admin account in the database
    """
    if current_user.is_admin < 2:
        abort(403)

    user = User.query.get(user_id)
    if user is None or not user.is_admin:
        abort(404)

    if user.is_admin == 1:
        user.is_admin = 2

    db.session.commit()

    log_operation(OperationType.PROMOTED_ADMIN, user)

    return get_template_attribute('components/administration/account_management.html', 'account_list_item_role_manage_role_delete_button')(user, url_for('view.delete_admin', user_id=user.id), "as an administrator")

@view.route("administration/edit_admin/<int:user_id>/demote", methods=["PATCH"])
@login_required
def demote_admin(user_id):
    """
    Route to demote an admin account to a moderator or admin account in the database
    """
    if current_user.is_admin < 2:
        abort(403)

    user = User.query.get(user_id)
    if user is None or not user.is_admin:
        abort(404)

    if user.is_admin == 2:
        user.is_admin = 1

    db.session.commit()

    log_operation(OperationType.DEMOTED_ADMIN, user)

    return get_template_attribute('components/administration/account_management.html', 'account_list_item_role_manage_role_delete_button')(user, url_for('view.delete_admin', user_id=user.id), "as an administrator")

@view.route("/administration/users")
@login_required
def display_users():
    """
    Route to display the user management page for editing user accounts
    """
    if current_user.is_admin < 2:
        abort(403)

    query = User.query.order_by(User.surname)

    user_ids = get_ids_from_query(User,query)

    session["list_items"] = user_ids

    current_iteration_ids, more_items_available, session["position"] = get_next_items(user_ids)

    users = get_objects_from_ids(User,current_iteration_ids)

    return render_template('administration/users/users.html', current_user=current_user, users=users, search_query='', more_items_available=more_items_available)

@view.route("administration/users/load_more_users")
@login_required
def users_load_more_users():
    if current_user.is_admin < 2:
        abort(403)

    current_iteration_ids, more_items_available, session["position"] = get_next_items(session.get("list_items"), session.get("position"))

    current_iteration_users = get_objects_from_ids(User, current_iteration_ids)

    return render_template("components/administration/users/user_list.html", users = current_iteration_users, more_items_available = more_items_available)

@view.route("/administration/users/search_users")
@login_required
def users_search_users():
    if current_user.is_admin < 2:
        abort(403)

    query = request.args.get("search_for_users", "")

    user_ids = find_users_query(query).with_entities(User.id).all()
    user_ids = [user_id[0] for user_id in user_ids]

    session["list_items"] = user_ids

    current_iteration_ids, more_items_available, session["position"] = get_next_items(user_ids)

    current_iteration_users = get_objects_from_ids(User,current_iteration_ids)

    return render_template("components/administration/users/user_list.html", current_user = current_user, users = current_iteration_users, more_items_available = more_items_available)

@view.route("administration/users/add_user")
@login_required
def display_add_user():

    if current_user.is_admin < 2:
            abort(403)

    return render_template("administration/users/add_user/add_user.html", current_user = current_user, submit_url = url_for("view.add_user"), user = User())

@view.route("administration/users/add_user", methods = ["POST"])
@login_required
def add_user():

    if current_user.is_admin < 2:
            abort(403)

    
    email = request.form.get('email')

    if (not verify_email_form(email)) or email_exists_in_db(email):
            return render_template(
                "administration/users/add_user/add_user.html",
                current_user=current_user,
                submit_url=url_for("view.add_user"),
                user=User(),
            )

    firstname = request.form.get('firstname')
    surname = request.form.get('surname')
    
    user = User()

    user.firstname = firstname
    user.surname = surname
    user.name = user.firstname + " " + user.surname
    user.email = email

    db.session.add(user)
    db.session.commit()

    log_operation(OperationType.ADDED_USER_BY_ADMIN, user)

    return redirect(url_for("view.display_users"))
    

@view.route("administration/users/edit_user/<int:user_id>", methods = ["GET"])
@login_required
def display_edit_user(user_id):

    if current_user.is_admin < 2:
            abort(403)

    user = User.query.filter(User.id==int(user_id)).one_or_404()
    return render_template("administration/users/edit_user/edit_user.html", current_user = current_user, submit_url = url_for("view.edit_user", user_id = user_id), user = user )

@view.route("administration/users/edit_user/<int:user_id>", methods = ["POST"])
@login_required
def edit_user(user_id):

    if current_user.is_admin < 2:
            abort(403)

    user = User.query.filter(User.id==user_id).one_or_404()
    new_firstname = request.form.get('firstname')
    new_surname = request.form.get('surname')
    new_email = request.form.get('email')

    if (not verify_email_form(new_email)) or email_exists_in_db(new_email, user_id):
        return render_template(
            "administration/users/edit_user/edit_user.html",
            current_user=current_user,
            submit_url=url_for("view.edit_user", user_id=user_id),
            user=user,
        )
    
    user.name = new_firstname + " " + new_surname
    user.firstname = new_firstname
    user.surname = new_surname
    user.email = new_email

    db.session.commit()

    log_operation(OperationType.EDITED_USER, user)

    return redirect(url_for("view.display_users"))



@view.route("administration/users/delete_user/<int:user_id>", methods = ["DELETE"])
@login_required
def delete_user(user_id):

    if current_user.is_admin < 2:
            abort(403)

    user = User.query.filter_by(id=user_id).one_or_404()

    db.session.delete(user)
    db.session.commit()

    log_operation(OperationType.DELETED_USER, user)

    return "", 200


@view.route("administration/history")
@login_required
def display_history():
     
    if current_user.is_admin < 2:
        abort(403)

    query = Operation.query.order_by(Operation.id.desc())
    
    operation_ids = get_ids_from_query(Operation,query)

    session["list_items"] = operation_ids

    current_iteration_ids, more_items_available, session["position"] = get_next_items(operation_ids)

    operations = get_objects_from_ids(Operation,current_iteration_ids)

    return render_template("administration/history/history.html", current_user=current_user, operations = operations,more_items_available = more_items_available, search_query = "")

@view.route("administration/history/search_operations")
@login_required
def search_operations():

    if current_user.is_admin < 2:
        abort(403)

    search_query = request.args.get("search_for_operations", "").strip()
    query = Operation.query.outerjoin(User, Operation.done_by_id == User.id).order_by(Operation.id.desc())

    if search_query:
        search_pattern = f"%{search_query}%"
        matching_action_types = [
            action_type
            for action_type in OperationType
            if search_query.casefold() in action_type.value.casefold()
        ]
        search_conditions = [
            Operation.done_by_email.ilike(search_pattern),
            Operation.done_on_name.ilike(search_pattern),
            User.name.ilike(search_pattern),
            User.email.ilike(search_pattern),
            User.firstname.ilike(search_pattern),
            User.surname.ilike(search_pattern),
            cast(Operation.done_at, String).ilike(search_pattern),
            cast(Operation.id, String).ilike(search_pattern),
            cast(Operation.done_by_id, String).ilike(search_pattern),
            cast(Operation.done_on_id, String).ilike(search_pattern),
        ]
        if matching_action_types:
            search_conditions.append(Operation.action_type.in_(matching_action_types))
        query = query.filter(or_(*search_conditions))

    operation_ids = get_ids_from_query(Operation,query)
    session["list_items"] = operation_ids
    current_iteration_ids, more_items_available, session["position"] = get_next_items(operation_ids)
    operations = get_objects_from_ids(Operation,current_iteration_ids)

    return render_template("components/administration/history/history_list.html", operations = operations, more_items_available = more_items_available)

@view.route("administration/history/load_more_operations")
@login_required
def load_more_operations():

    if current_user.is_admin < 2:
        abort(403)

    current_iteration_ids, more_items_available, session["position"] = get_next_items(session.get("list_items"), session.get("position"))
    
    current_iteration_operations = get_objects_from_ids(Operation, current_iteration_ids)
    
    return render_template("components/administration/history/history_list.html", operations = current_iteration_operations, more_items_available = more_items_available)

@view.route("administration/history/operation/<int:operation_id>")
@login_required
def display_operation_detail(operation_id):

    if current_user.is_admin < 2:
        abort(403)

    operation = Operation.query.filter(Operation.id==int(operation_id)).one_or_none()

    return render_template("administration/history/operation/operation.html", current_user = current_user, operation = operation)