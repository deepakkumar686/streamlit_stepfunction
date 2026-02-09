#!/bin/bash
# Bash script to extend AWS session duration
# Usage: ./extend_aws_session.sh [duration_in_hours]

DURATION_HOURS=${1:-8}  # Default to 8 hours if not provided

# Validate duration (max 12 hours)
if [ "$DURATION_HOURS" -gt 12 ]; then
    echo "⚠️  Maximum session duration is 12 hours. Using 12 hours instead."
    DURATION_HOURS=12
fi

if [ "$DURATION_HOURS" -lt 1 ]; then
    echo "⚠️  Minimum session duration is 1 hour. Using 1 hour instead."
    DURATION_HOURS=1
fi

# Convert hours to seconds
DURATION_SECONDS=$((DURATION_HOURS * 3600))

echo "🔐 Logging in to AWS with $DURATION_HOURS hour(s) session duration..."
echo "   (This equals $DURATION_SECONDS seconds)"

# Login with extended session duration
saml2aws login --idp-account trilogy --session-duration $DURATION_SECONDS

if [ $? -eq 0 ]; then
    echo "✅ Successfully authenticated!"
    echo ""
    echo "📋 To verify your session, run:"
    echo "   aws sts get-caller-identity --profile trilogy"
    echo ""
    echo "💡 Your credentials will expire in approximately $DURATION_HOURS hour(s)"
else
    echo "❌ Authentication failed. Please check your credentials."
    echo ""
    echo "💡 If you get an error about session duration, the IAM role may not allow"
    echo "   sessions longer than 1 hour. Contact your AWS administrator."
fi

