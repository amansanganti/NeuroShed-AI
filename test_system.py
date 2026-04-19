from monitor import get_active_apps
from ml_intent import predict_intent


apps = get_active_apps()
intent = predict_intent(apps)

print("Apps:", apps)
print("Detected Intent:", intent)
