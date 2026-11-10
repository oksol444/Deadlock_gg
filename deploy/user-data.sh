#!/bin/bash
# User data dla Launch Template (Advanced details -> User data).
# Obraz AMI ma już aplikację i włączoną usługę - tu tylko upewniamy się, że wystartowała
# z aktualną konfiguracją z SSM Parameter Store.
systemctl restart deadlock.service
