from datetime import datetime

from sqlalchemy import DateTime, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class MediaFile(Base):
    """Копія фото в базі — для хостингу без постійного диска (MEDIA_IN_DB). На своєму сервері порожня."""

    __tablename__ = "media_files"

    # Шлях у папці media: products/7/ab12.webp або thumbs/products/7/ab12.webp
    path: Mapped[str] = mapped_column(String(500), primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
