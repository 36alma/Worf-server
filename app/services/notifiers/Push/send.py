import json
import asyncio
import requests
from db.session import SessionLocal
from core import config,logger,PushSendError
from typing import Dict, Any, List
from models import push_tokens_model, notification_preferences_model
import uuid6
from schemas.JSON import DataJson
from conf.notifiers.structures.base import BaseNotifier
from jinja2 import Environment, FileSystemLoader
from pathlib import Path
class PushSend():
    """
    Push notification sending service that handles Expo push notifications.
    
    This class processes push notification requests by loading JSON configuration
    from a file, retrieving active push tokens for specified users from the database,
    creating notification messages, and sending them via Expo's push notification API.
    Each notification attempt is logged to the database for tracking purposes.
    
    Attributes:
        user_id (List[str]): List of user IDs to send push notifications to.
        root (str): Root directory path where the JSON notification file is located.
        filename (str): Name of the JSON file containing notification data.
        push_id (uuid.UUID): Unique identifier for this push notification batch.
        json (dict): Parsed JSON data from the notification file.
        datajson (DataJson): Validated notification data object containing:
            - title: Notification title
            - body: Notification body text
            - data: Additional data payload
            - sound: Sound to play for the notification
            - priority: Notification priority level
        users_token (List[str]): List of active push tokens for the specified users.
        message (Dict[str, Any]): Formatted message payload ready to send to Expo.
    
    Example:
        >>> push_sender = PushSend(
        ...     user_id=["user-123", "user-456"],
        ...     root="/notifications",
        ...     filename="welcome.json"
        ... )
        >>> result = push_sender()
        >>> # Returns Expo API response with notification status
    """
    def __init__(self,user_id:List[str],root:str,filename:str,message_obj:BaseNotifier):
        """
        Initialize the PushSend service with user IDs and notification file path.
        
        Args:
            user_id: List of user IDs to send push notifications to.
            root: Root directory path where the JSON notification file is located.
            filename: Name of the JSON file containing notification data.
        
        The constructor automatically:
        - Generates a unique push_id for this notification batch
        - Loads and parses the JSON notification file
        - Validates the JSON data using DataJson schema
        - Retrieves active push tokens for all specified users
        - Creates the notification message payload
        
        Raises:
            FileNotFoundError: If the JSON file cannot be found at the specified path.
            json.JSONDecodeError: If the JSON file contains invalid JSON.
            ValidationError: If the JSON data doesn't match the DataJson schema.
        """
        self.user_id = user_id
        self.root = root
        self.filename = filename
        self.message_obj = message_obj
        self.push_id = uuid6.uuid7()
        self.__jsontodict()
        self.datajson = DataJson(**self.json)
        self.__getuserspushtoken()
        self.__createmessage()

    async def __call__(self):
        """
        Make the class callable to send push notifications.
        
        Returns:
            dict: Expo API response containing notification status and ticket IDs.
                The response typically includes:
                - "data": List of notification results with status and ticket IDs
                - "errors": List of any errors encountered
        
        Raises:
            PushSendError: If the request to Expo API fails or returns an error status.
        """
        return await asyncio.to_thread(self.__send)

    def __jsontodict(self):
        """
        Load and parse the JSON notification file.
        
        Reads the JSON file from the specified root directory and filename,
        then parses it into a dictionary. The parsed JSON is stored in self.json.
        
        Raises:
            FileNotFoundError: If the JSON file cannot be found.
            json.JSONDecodeError: If the file contains invalid JSON.
        """
        with open(f"{self.root}/{self.filename}", "r",encoding="utf-8") as file:
            self.json = json.load(file)

    def __getuserspushtoken(self):
        """
        Retrieve active push tokens for all specified users and log notification attempts.
        
        For each user ID:
        1. Queries the database for all push tokens associated with that user
        2. Filters to only include active tokens (is_active == True)
        3. Collects active tokens for sending
        4. Logs each notification attempt to the NotificationLogs table
        
        The method stores active tokens in self.users_token. If no active tokens
        are found for any user, a warning is logged. Inactive tokens are skipped
        with debug-level logging.
        
        Note:
            Each notification attempt is logged to the database with status "Send"
            before the actual push notification is sent.
        """
        users_token:List[str] = []
        tokens_to_log: List[tuple[str, str]] = []
        for user_id in self.user_id:
            with SessionLocal() as Session:
                user_token = Session.query(push_tokens_model.PushTokens).filter(push_tokens_model.PushTokens.user_id == user_id)
                if user_token:
                    for i in user_token:
                        if i.is_active == True:
                            users_token.append(i.token)
                            tokens_to_log.append((user_id, i.token))
                        else:
                            logger.debug(True, f"Inactive push token skipped for user {user_id}: {i.token}")
        if tokens_to_log:
            with SessionLocal() as session:
                for user_id, token in tokens_to_log:
                    session.add(
                        notification_preferences_model.NotificationLogs(
                            user_id=user_id,
                            push_id=self.push_id,
                            token=token,
                            title=self.datajson.title,
                            body=self.datajson.body,
                            data=self.datajson.data,
                            status=notification_preferences_model.Status_Type.Send,
                        )
                    )
                session.commit()
            logger.Log(True,f"Push notification logged for users: {', '.join(sorted({uid for uid, _ in tokens_to_log}))}")
        else:
            logger.warning(True, f"No active push tokens found for users: {', '.join(self.user_id)}")
        self.users_token = users_token

    def __createmessage(self):
        """
        Create the notification message payload for Expo API.
        
        Formats the notification data into the structure expected by Expo's
        push notification API. The message includes:
        - to: List of push tokens to send to
        - title: Notification title
        - body: Notification body text
        - data: Additional data payload (defaults to empty dict if None)
        - sound: Sound to play for the notification
        - priority: Notification priority level
        
        The formatted message is stored in self.message.
        """
        self.message:Dict[str,Any]= {
        "to": self.users_token,
        "title": self.datajson.title,
        "body": self.datajson.body,
        "data": self.datajson.data or {},
        "sound": self.datajson.sound,
        "priority": self.datajson.priority, 
        }

    def __send(self):
        """
        Send push notifications via Expo's push notification API.
        
        Makes a POST request to Expo's push notification endpoint with the
        formatted message payload. Includes authentication header if
        EXPO_ACCESS_TOKEN is configured.
        
        Returns:
            dict: JSON response from Expo API containing:
                - "data": List of notification results with status and ticket IDs
                - "errors": List of any errors encountered (if any)
        
        Raises:
            PushSendError: If the HTTP request fails, times out, or returns
                a non-2xx status code. The error message includes the push_id
                for tracking purposes.
        
        Note:
            Request timeout is set to 15 seconds. If EXPO_ACCESS_TOKEN is
            configured in the environment, it will be included as a Bearer token
            in the Authorization header.
        """
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if config.EXPO_ACCESS_TOKEN:
            headers["Authorization"] = f"Bearer {config.EXPO_ACCESS_TOKEN}"
        try:
            self.__replace_data()
            r = requests.post(config.EXPO_PUSH_URL,json=self.message,headers=headers,timeout=15)
            r.raise_for_status()
            payload = r.json()
        except requests.RequestException as e:
            raise PushSendError(f"(PUSH_ID:{self.push_id}) {e}")
        return payload

    def __replace_data(self):
        env = Environment(loader=FileSystemLoader(f"{self.message_obj.push_template_root}/{self.message_obj.push_template_file}"))
        template = env.get_template(self.message_obj.push_template_file)
        self.message["body"] = template.render(self.message_obj.data)
        self.message["title"] = template.render(self.message_obj.data)
        self.message["data"] = template.render(self.message_obj.data)
        return self.message
