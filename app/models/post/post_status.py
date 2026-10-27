import enum


class PostStatus(str, enum.Enum):
    """Bejegyzés életciklus-állapota."""
    DRAFT = "draft"          # vázlat: csak a szerző látja
    PENDING_REVIEW = "pending_review"  # jóváhagyásra beküldve; a szerző és a bírálók látják, nem szerkeszthető
    SCHEDULED = "scheduled"  # időzített: a `publish_at` időpontban automatikusan publikálódik; csak a szerző látja
    PUBLISHED = "published"  # publikus: a hozzáféréssel rendelkezők látják
    ARCHIVED = "archived"    # archivált: alapból nem jelenik meg a panelen
