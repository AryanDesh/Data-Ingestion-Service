from datetime import datetime, timezone
from app import db


class StoreBrand(db.Model):
    __tablename__ = "store_brands"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)


class StoreType(db.Model):
    __tablename__ = "store_types"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)


class City(db.Model):
    __tablename__ = "cities"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)


class State(db.Model):
    __tablename__ = "states"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)


class Country(db.Model):
    __tablename__ = "countries"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)


class Region(db.Model):
    __tablename__ = "regions"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)


LOOKUP_MODELS = {
    "store_brand": StoreBrand,
    "store_type": StoreType,
    "city": City,
    "state": State,
    "country": Country,
    "region": Region,
}


class Store(db.Model):
    __tablename__ = "stores"
    id = db.Column(db.Integer, primary_key=True)
    store_id = db.Column(db.String(255), unique=True, nullable=False)
    store_external_id = db.Column(db.String(255), default="")
    name = db.Column(db.String(255), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    store_brand_id = db.Column(db.Integer, db.ForeignKey("store_brands.id", ondelete="SET NULL"))
    store_type_id = db.Column(db.Integer, db.ForeignKey("store_types.id", ondelete="SET NULL"))
    city_id = db.Column(db.Integer, db.ForeignKey("cities.id", ondelete="SET NULL"))
    state_id = db.Column(db.Integer, db.ForeignKey("states.id", ondelete="SET NULL"))
    country_id = db.Column(db.Integer, db.ForeignKey("countries.id", ondelete="SET NULL"))
    region_id = db.Column(db.Integer, db.ForeignKey("regions.id", ondelete="SET NULL"))
    latitude = db.Column(db.Float, default=0.0)
    longitude = db.Column(db.Float, default=0.0)
    is_active = db.Column(db.Boolean, default=True)
    created_on = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    modified_on = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                            onupdate=lambda: datetime.now(timezone.utc))


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    first_name = db.Column(db.String(150), default="")
    last_name = db.Column(db.String(150), default="")
    email = db.Column(db.String(254), nullable=False)
    user_type = db.Column(db.Integer, default=1)
    phone_number = db.Column(db.String(32), default="")
    supervisor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    is_active = db.Column(db.Boolean, default=True)
    created_on = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    modified_on = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                            onupdate=lambda: datetime.now(timezone.utc))


class PermanentJourneyPlan(db.Model):
    __tablename__ = "permanent_journey_plans"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    store_id = db.Column(db.Integer, db.ForeignKey("stores.id", ondelete="CASCADE"), nullable=False)
    date = db.Column(db.Date)
    is_active = db.Column(db.Boolean, default=True)
    created_on = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    modified_on = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                            onupdate=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.UniqueConstraint("user_id", "store_id", "date"),)
