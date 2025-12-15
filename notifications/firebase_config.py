import firebase_admin
from firebase_admin import credentials, messaging
from django.conf import settings
import logging

logger = logging.getLogger(__name__)

# Initialize Firebase only once
if not firebase_admin._apps:
    try:
        firebase_config = settings.FIREBASE_CONFIG
        cred = credentials.Certificate(firebase_config)
        firebase_admin.initialize_app(cred)
        logger.info("Firebase initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize Firebase: {str(e)}")
        raise


def send_push_notification(token_list, title, body, data=None):
    """
    Send push notification to multiple user tokens.
    Ensures all data values are strings (Firebase requires this).
    """
    if not token_list:
        logger.warning("No FCM tokens provided")
        return 0

    # Clean and deduplicate tokens
    token_list = list(set([t for t in token_list if t]))
    if not token_list:
        return 0

    total_success = 0
    failed_tokens = []

    # ✅ Convert all data values to strings (important for Firebase)
    if data:
        data = {str(k): str(v) if v is not None else "" for k, v in data.items()}
    else:
        data = {}

    # Log payload for debugging
    logger.info(f"Sending FCM notification: title='{title}', body='{body}', data={data}")

    if hasattr(messaging, 'send_multicast') and hasattr(messaging, 'MulticastMessage'):
        batch_size = 500
        for i in range(0, len(token_list), batch_size):
            batch = token_list[i:i + batch_size]
            message = messaging.MulticastMessage(
                notification=messaging.Notification(
                    title=title,
                    body=body
                ),
                data=data,
                tokens=batch,
            )

            try:
                response = messaging.send_multicast(message)
                total_success += response.success_count

                if response.failure_count > 0:
                    for idx, resp in enumerate(response.responses):
                        if not resp.success:
                            failed_token = batch[idx]
                            failed_tokens.append(failed_token)
                            logger.warning(
                                f"Failed to send to token {failed_token[:20]}...: {resp.exception}"
                            )

                logger.info(
                    f"Batch sent: {response.success_count}/{len(batch)} successful"
                )

            except Exception as e:
                logger.error(f"Error sending notification batch: {str(e)}")

    else:
        logger.info("Using legacy Firebase API (send_all)")
        messages = []
        for token in token_list:
            messages.append(
                messaging.Message(
                    notification=messaging.Notification(title=title, body=body),
                    data=data,
                    token=token,
                )
            )

        batch_size = 500
        for i in range(0, len(messages), batch_size):
            batch = messages[i:i + batch_size]
            try:
                if hasattr(messaging, 'send_all'):
                    response = messaging.send_all(batch)
                    total_success += response.success_count
                else:
                    for idx, message in enumerate(batch):
                        try:
                            messaging.send(message)
                            total_success += 1
                        except Exception as e:
                            failed_tokens.append(token_list[i + idx])
                            logger.error(f"Failed to send message: {str(e)}")
            except Exception as e:
                logger.error(f"Error sending notification batch: {str(e)}")

    logger.info(f"Total notifications sent: {total_success}/{len(token_list)}")
    if failed_tokens:
        logger.warning(f"Failed tokens count: {len(failed_tokens)}")

    return total_success

def send_single_notification(token, title, body, data=None):
    """Send push notification to a single device token"""
    if not token:
        return False
    
    message = messaging.Message(
        notification=messaging.Notification(
            title=title,
            body=body
        ),
        data=data or {},
        token=token,
    )
    
    try:
        response = messaging.send(message)
        logger.info(f"Successfully sent message: {response}")
        return True
    except Exception as e:
        logger.error(f"Error sending notification: {str(e)}")
        return False