from datetime import date, datetime

from extensions import db


class ResistType(db.Model):
    __tablename__ = "resist_types"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    desc = db.Column(db.String(200), nullable=True)


class Machine(db.Model):
    __tablename__ = "machines"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)


class Batch(db.Model):
    __tablename__ = "batches"
    __table_args__ = (db.UniqueConstraint('batch_no', 'model_id', name='_batch_model_uc'),)

    id = db.Column(db.Integer, primary_key=True)
    batch_no = db.Column(db.String(50), index=True, nullable=False)
    model_id = db.Column(db.Integer, db.ForeignKey("resist_types.id"), nullable=False)
    model = db.relationship("ResistType", backref=db.backref("batches", lazy=True))
    in_date = db.Column(db.Date, nullable=False)
    expire_date = db.Column(db.Date, nullable=True)
    out_date = db.Column(db.Date, nullable=True)
    out_person = db.Column(db.String(50), nullable=True)
    machine = db.Column(db.String(50), nullable=True)


class ChemicalType(db.Model):
    __tablename__ = "chemical_type"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)

    batches = db.relationship("ChemicalBatch", backref="type", lazy=True)


class ChemicalBatch(db.Model):
    __tablename__ = "chemical_batch"

    id = db.Column(db.Integer, primary_key=True)
    type_id = db.Column(db.Integer, db.ForeignKey("chemical_type.id"), nullable=False)

    batch_no = db.Column(db.String(50), nullable=False)
    qty = db.Column(db.Float, nullable=False)

    in_date = db.Column(db.Date, default=date.today)
    out_date = db.Column(db.Date, nullable=True)

    remark = db.Column(db.String(200))


class ProcessConfig(db.Model):
    """Configured project/wafer/layer options for creating LayerRun."""

    __tablename__ = "process_config"
    __table_args__ = (db.UniqueConstraint("project", "wafer", "layer", name="uq_process_config"),)

    id = db.Column(db.Integer, primary_key=True)
    project = db.Column(db.String(80), nullable=False)
    wafer = db.Column(db.String(80), nullable=False)
    layer = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class LayerRun(db.Model):
    """LayerRun实体，主键使用 layerRunId 文本."""

    __tablename__ = "layer_runs"

    id = db.Column(db.String(200), primary_key=True)  # LayerRunID，例如 Z5_Pilot_03_CPW
    project = db.Column(db.String(80), nullable=False, index=True)
    wafer = db.Column(db.String(80), nullable=False, index=True)
    layer = db.Column(db.String(120), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class StepRun(db.Model):
    """StepRun实体，主键使用 stepRunId 文本."""

    __tablename__ = "step_runs"
    __table_args__ = (db.UniqueConstraint("layer_run_id", "step_code", name="uq_step_layer_code"),)

    id = db.Column(db.String(240), primary_key=True)  # stepRunId，例如 Z5_Pilot_03_CPW_EXP
    layer_run_id = db.Column(db.String(200), db.ForeignKey("layer_runs.id"), nullable=False, index=True)
    step_code = db.Column(db.String(80), nullable=False)
    step_name = db.Column(db.String(200), nullable=True)
    equipment = db.Column(db.String(120), nullable=True)
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class StepParam(db.Model):
    """Step 参数记录，values 以 JSON 存储动态列."""

    __tablename__ = "step_params"
    __table_args__ = (db.Index("idx_param_step_run_id", "step_run_id"),)

    id = db.Column(db.Integer, primary_key=True)
    step_run_id = db.Column(db.String(240), db.ForeignKey("step_runs.id"), nullable=False)
    values = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
