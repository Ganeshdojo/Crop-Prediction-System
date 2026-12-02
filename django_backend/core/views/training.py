from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from core.models import Dataset, TrainedModel
from core.serializers import DatasetSerializer, TrainedModelSerializer
from ml.training import train_model
from ml.utils import DATASET_PATH, MODELS_PATH
import pandas as pd
import os
import json
import socket
import uuid
from datetime import datetime


def _is_mongo_available():
    """Quickly check whether MongoDB is reachable without waiting 30s."""
    if os.environ.get("MONGODB_URI"):
        return True
    try:
        with socket.create_connection(("localhost", 27017), timeout=0.3):
            return True
    except OSError:
        return False


def _datasets_index_path():
    os.makedirs(DATASET_PATH, exist_ok=True)
    return os.path.join(DATASET_PATH, "_datasets_index.json")


def _load_local_datasets():
    path = _datasets_index_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_local_dataset(dataset_id, record):
    datasets = _load_local_datasets()
    datasets[dataset_id] = record
    with open(_datasets_index_path(), "w", encoding="utf-8") as f:
        json.dump(datasets, f, indent=2)


class DatasetUploadView(APIView):
    def post(self, request):
        try:
            file = request.FILES.get("dataset")
            if not file:
                return Response(
                    {"error": "No file provided"}, status=status.HTTP_400_BAD_REQUEST
                )

            # Validate file type
            if not file.name.endswith(".csv"):
                return Response(
                    {"error": "Only CSV files are supported"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Read and validate dataset
            try:
                df = pd.read_csv(file)
            except Exception as e:
                return Response(
                    {"error": f"Invalid CSV file: {str(e)}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Ensure the dataset directory exists
            os.makedirs(DATASET_PATH, exist_ok=True)
            print(f"Dataset directory path: {DATASET_PATH}")  # Debug log

            # Generate a unique filename to avoid conflicts
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            unique_filename = f"{timestamp}_{file.name}"
            file_path = os.path.join(DATASET_PATH, unique_filename)
            print(f"Full file path: {file_path}")  # Debug log

            # Save the file to the dataset directory
            with open(file_path, "wb+") as destination:
                for chunk in file.chunks():
                    destination.write(chunk)

            columns = df.columns.tolist()
            row_count = len(df)
            created_at = datetime.now().isoformat()
            dataset_id = None

            if _is_mongo_available():
                try:
                    dataset = Dataset.objects.create(
                        name=file.name,
                        file_path=file_path,
                        columns=columns,
                        row_count=row_count,
                    )
                    dataset_id = str(dataset.id)
                    created_at = dataset.created_at
                except Exception as mongo_err:
                    print(f"MongoDB unavailable, falling back to local index: {mongo_err}")

            if not dataset_id:
                dataset_id = uuid.uuid4().hex
                _save_local_dataset(
                    dataset_id,
                    {
                        "id": dataset_id,
                        "name": file.name,
                        "file_path": file_path,
                        "columns": columns,
                        "row_count": row_count,
                        "created_at": created_at,
                    },
                )

            # Return response with both relative and absolute paths
            response_data = {
                "name": file.name,
                "file_path": file_path,  # Return absolute path
                "relative_path": os.path.join("sample_datasets", unique_filename),
                "columns": columns,
                "row_count": row_count,
                "created_at": created_at,
                "dataset_id": dataset_id,
            }
            print(f"Response data: {response_data}")  # Debug log
            return Response(response_data, status=status.HTTP_201_CREATED)
        except Exception as e:
            print(f"Error in dataset upload: {str(e)}")  # Debug log
            return Response(
                {"error": f"Error processing dataset: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ModelTrainingView(APIView):
    def post(self, request):
        print("Received training request:", request.data)  # Debug log

        dataset_id = request.data.get("dataset_id")
        algorithm = request.data.get("algorithm")

        if not dataset_id:
            print("Missing dataset_id")  # Debug log
            return Response(
                {"error": "Dataset ID is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not algorithm:
            print("Missing algorithm")  # Debug log
            return Response(
                {"error": "Algorithm is required"}, status=status.HTTP_400_BAD_REQUEST
            )

        print(
            f"Starting training with dataset ID: {dataset_id}, algorithm: {algorithm}"
        )  # Debug log

        try:
            dataset_name = None
            dataset_file_path = None

            local_datasets = _load_local_datasets()
            if dataset_id in local_datasets:
                dataset_name = local_datasets[dataset_id]["name"]
                dataset_file_path = local_datasets[dataset_id]["file_path"]
            elif _is_mongo_available():
                dataset = Dataset.objects.get(id=dataset_id)
                dataset_name = dataset.name
                dataset_file_path = dataset.file_path

            if not dataset_file_path or not os.path.exists(dataset_file_path):
                print(f"Dataset not found with ID: {dataset_id}")  # Debug log
                return Response(
                    {"error": "Dataset not found"},
                    status=status.HTTP_404_NOT_FOUND,
                )

            print(f"Found dataset: {dataset_name} at {dataset_file_path}")  # Debug log

            # Train model using the absolute file path
            model_metrics = train_model(algorithm, dataset_file_path)

            if not model_metrics.get("success", False):
                raise Exception(model_metrics.get("error", "Training failed"))

            model_name = f"{algorithm}_{dataset_name}"
            if _is_mongo_available():
                try:
                    model = TrainedModel(
                        name=model_name,
                        algorithm=algorithm,
                        metrics=model_metrics,
                        file_path=model_metrics["model_path"],
                    ).save()
                    serializer = TrainedModelSerializer(model)
                    return Response(serializer.data, status=status.HTTP_201_CREATED)
                except Exception as mongo_err:
                    print(f"MongoDB save skipped, returning local result: {mongo_err}")

            return Response(
                {
                    "name": model_name,
                    "algorithm": algorithm,
                    "metrics": model_metrics,
                    "file_path": model_metrics["model_path"],
                    "created_at": datetime.now().isoformat(),
                },
                status=status.HTTP_201_CREATED,
            )
        except Dataset.DoesNotExist:
            print(f"Dataset not found with ID: {dataset_id}")  # Debug log
            return Response(
                {"error": "Dataset not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            print(f"Training error: {str(e)}")  # Debug log
            return Response(
                {"error": f"Training failed: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ActiveModelView(APIView):
    def get(self, request):
        try:
            from ml.prediction import load_default_model
            from django.conf import settings

            model_path = os.path.join(
                settings.BASE_DIR, "ml", "models", "default_model.pkl"
            )
            model = load_default_model()
            if not model:
                return Response(
                    {"available": False}, status=status.HTTP_200_OK
                )

            algo_label = (
                "Random Forest"
                if getattr(model, "algorithm", "") == "random_forest"
                else "XGBoost"
            )
            crop_count = (
                len(model.label_encoder.classes_)
                if hasattr(model, "label_encoder")
                and hasattr(model.label_encoder, "classes_")
                else 0
            )
            updated_at = (
                datetime.fromtimestamp(os.path.getmtime(model_path)).isoformat()
                if os.path.exists(model_path)
                else None
            )
            return Response(
                {
                    "available": True,
                    "algorithm": algo_label,
                    "crop_count": crop_count,
                    "updated_at": updated_at,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            return Response(
                {"available": False, "error": str(e)},
                status=status.HTTP_200_OK,
            )
