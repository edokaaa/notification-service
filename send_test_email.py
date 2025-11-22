"""
Send test email to specific recipient
"""
import os
from dotenv import load_dotenv
from mailjet_rest import Client

# Load environment variables
load_dotenv()

def send_test_email(recipient_email: str):
    """Send a test email to specified recipient"""
    
    # Get credentials from environment
    api_key = os.getenv('MAILJET_API_KEY')
    secret_key = os.getenv('MAILJET_SECRET_KEY')
    from_email = os.getenv('MAILJET_FROM_EMAIL')
    from_name = os.getenv('MAILJET_FROM_NAME', 'Notification Service')
    
    print(f"📧 Sending test email to: {recipient_email}")
    print(f"   From: {from_name} <{from_email}>")
    print()
    
    try:
        # Initialize Mailjet client
        mailjet = Client(auth=(api_key, secret_key), version='v3.1')
        
        # Prepare email
        data = {
            'Messages': [
                {
                    "From": {
                        "Email": from_email,
                        "Name": from_name
                    },
                    "To": [
                        {
                            "Email": recipient_email,
                            "Name": "Test Recipient"
                        }
                    ],
                    "Subject": "🚗 Test Email from Ride My Car Notification Service",
                    "TextPart": "Hello! This is a test email from Ride My Car notification service. Your email integration is working perfectly!",
                    "HTMLPart": """
                    <div style="font-family: Arial, sans-serif; padding: 20px; max-width: 600px; background-color: #f9f9f9;">
                        <div style="background-color: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                            <h2 style="color: #2196F3; margin-top: 0;">🚗 Ride My Car</h2>
                            <h3 style="color: #4CAF50;">✅ Email Service Test Successful!</h3>
                            
                            <p style="font-size: 16px; line-height: 1.6; color: #333;">
                                Hello! This is a test email from your <strong>Ride My Car</strong> notification service.
                            </p>
                            
                            <div style="background-color: #e8f5e9; padding: 15px; border-radius: 5px; margin: 20px 0;">
                                <p style="margin: 0; color: #2e7d32;">
                                    ✓ Mailjet integration is working correctly<br>
                                    ✓ Email delivery is operational<br>
                                    ✓ Your notification service is ready to use
                                </p>
                            </div>
                            
                            <p style="font-size: 14px; color: #666;">
                                This email confirms that your notification microservice can successfully send emails 
                                through Mailjet. You're all set to start sending notifications to your users!
                            </p>
                            
                            <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                            
                            <p style="color: #999; font-size: 12px; margin: 0;">
                                <strong>Ride My Car - Notification Service</strong><br>
                                Sent from: {from_email}<br>
                                Powered by Mailjet
                            </p>
                        </div>
                    </div>
                    """.format(from_email=from_email)
                }
            ]
        }
        
        # Send email
        print("📤 Sending email...")
        result = mailjet.send.create(data=data)
        
        if result.status_code == 200:
            response_data = result.json()
            print("\n✅ SUCCESS! Email sent successfully!")
            print(f"   Status: {result.status_code}")
            print(f"   Message ID: {response_data['Messages'][0]['To'][0]['MessageID']}")
            print(f"   Recipient: {recipient_email}")
            print(f"\n📬 Email should arrive shortly at {recipient_email}")
            return True
        else:
            print(f"\n❌ Failed to send email")
            print(f"   Status Code: {result.status_code}")
            print(f"   Response: {result.json()}")
            return False
            
    except Exception as e:
        print(f"\n❌ Exception occurred: {type(e).__name__}")
        print(f"   Error: {str(e)}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("📧 SENDING TEST EMAIL")
    print("=" * 60)
    print()
    
    recipient = "rhownie@gmail.com"
    success = send_test_email(recipient)
    
    print()
    print("=" * 60)
