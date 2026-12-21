from enum import Enum


class UserRole(str, Enum):
    ADMIN = "admin"
    ORGANIZER = "organizer"


class RsvpStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    PARTIAL = "partial"
    DECLINED = "declined"


class FamilySide(str, Enum):
    BRIDE = "novia"
    GROOM = "novio"
    BOTH = "ambos"
    FRIENDS = "amigos"
