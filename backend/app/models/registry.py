from sqlalchemy import Column, String, Float, Boolean, Integer, CheckConstraint, UniqueConstraint, LargeBinary
import uuid
from app.database.base import Base
from app.utils.time import UTCDateTime, utcnow

from app.schemas.cost import ModelTier
from sqlalchemy import Enum


class ModelRegistry(Base):
    __tablename__ = "models"
    __table_args__ = (
        CheckConstraint("cost_per_1k_tokens >= 0", name="ck_models_non_negative_cost"),
        CheckConstraint("context_window > 0", name="ck_models_positive_context_window"),
        CheckConstraint("max_output_tokens > 0", name="ck_models_positive_max_output_tokens"),
    )

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, unique=True, index=True, nullable=False)
    provider = Column(String, nullable=False)
    description = Column(String, nullable=True)
    
    # Capabilities and pricing
    tier = Column(Enum(ModelTier, native_enum=False, values_callable=lambda enum: [v.value for v in enum]),
                  default=ModelTier.FAST, nullable=False)
    input_cost_per_1k = Column(Float, nullable=True)
    output_cost_per_1k = Column(Float, nullable=True)

    @property
    def input_rate(self):
        return self.input_cost_per_1k if self.input_cost_per_1k is not None else self.cost_per_1k_tokens

    @property
    def output_rate(self):
        return self.output_cost_per_1k if self.output_cost_per_1k is not None else self.cost_per_1k_tokens

    cost_per_1k_tokens = Column(Float, default=0.0)
    supports_streaming = Column(Boolean, default=False)
    supports_vision = Column(Boolean, default=False)
    supports_tools = Column(Boolean, default=False)
    supports_function_calling = Column(Boolean, default=False)
    supports_json_mode = Column(Boolean, default=False)
    
    context_window = Column(Integer, default=8192)
    max_output_tokens = Column(Integer, default=4096)
    
    is_active = Column(Boolean, default=True)
    
    created_at = Column(UTCDateTime, default=utcnow)
    updated_at = Column(UTCDateTime, default=utcnow, onupdate=utcnow)

class PersonalModel(Base):
    __tablename__ = "personal_models"
    __table_args__ = (UniqueConstraint("owner", "provider", "name", name="uq_personal_owner_model"),)

    id = Column(String, primary_key=True, default=lambda: "personal-" + uuid.uuid4().hex)
    owner = Column(String(64), nullable=False, index=True)
    provider = Column(String(32), nullable=False)
    name = Column(String(200), nullable=False)
    encrypted_key = Column(LargeBinary, nullable=False)
    status = Column(String(32), nullable=False)
    checked_at = Column(UTCDateTime, nullable=False)
