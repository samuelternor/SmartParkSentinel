from database import create_database, add_vehicle, get_vehicles
from datetime import datetime, timezone
import json
import logging
import uuid


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "operation_id": getattr(record, "operation_id", None),
            "event": getattr(record, "event", None),
            "hours_parked": getattr(record, "hours_parked", None),
            "status": getattr(record, "status", None),
            "error": getattr(record, "error", None),
        })


logger = logging.getLogger("smartpark")
logger.setLevel(logging.INFO)
logger.propagate = False

if not any(getattr(handler, "_smartpark_json_handler", False) for handler in logger.handlers):
    file_handler = logging.FileHandler("smartpark.log", encoding="utf-8", delay=True)
    file_handler.setFormatter(JsonFormatter())
    file_handler._smartpark_json_handler = True
    logger.addHandler(file_handler)


def _log_event(level, operation_id, event, hours_parked, status=None, error=None):
    logger.log(
        level,
        event,
        extra={
            "operation_id": operation_id,
            "event": event,
            "hours_parked": hours_parked,
            "status": status,
            "error": error,
        },
    )

def check_vehicle(plate, hours_parked, stolen_plates):
    if not plate:
        return "ALERT: Missing license plate"

    if plate.upper() in stolen_plates:
        return "ALERT: Possible stolen vehicle"

    if hours_parked >= 720:
        return "ALERT: Vehicle parked for 30+ days"

    if hours_parked >= 24:
        return "WARNING: Vehicle parked too long"

    return "Vehicle status: Normal"


def process_vehicles(vehicles, stolen_plates):
    for plate, hours in vehicles:
        operation_id = str(uuid.uuid4())
        status = None
        phase = "vehicle check"
        _log_event(logging.INFO, operation_id, "vehicle_check_started", hours)
        try:
            status = check_vehicle(plate, hours, stolen_plates)
            level = logging.INFO if status == "Vehicle status: Normal" else logging.WARNING
            _log_event(
                level, operation_id, "vehicle_check_completed", hours, status=status
            )
            phase = "database save"
            add_vehicle(plate, hours, status)
            _log_event(
                logging.INFO, operation_id, "vehicle_saved", hours, status=status
            )
        except Exception as exc:
            _log_event(
                logging.ERROR,
                operation_id,
                "vehicle_processing_failed",
                hours,
                status=status,
                error=f"{phase} failed: {type(exc).__name__}",
            )
            raise
        print(f"Plate: {plate or 'UNKNOWN'} | {status}")


if __name__ == "__main__":
    create_database()
    stolen_plates = {"ABC123", "XYZ789"}

    print("SMARTPARK SENTINEL")
    print("------------------")

    vehicles = [
        ("ABC123", 2),
        ("", 3),
        ("MEM456", 750),
        ("PARK123", 5),
    ]

    process_vehicles(vehicles, stolen_plates)

    print("\nVEHICLES SAVED IN DATABASE")
    print("--------------------------")

    for vehicle in get_vehicles():
        print(f"ID: {vehicle[0]} | Plate: {vehicle[1] or 'UNKNOWN'} | Hours: {vehicle[2]} | Status: {vehicle[3]}")
