from django.contrib.auth import authenticate
from rest_framework import serializers
from accounts.models import User
from stores.models import Store


class StoreMinimalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ["id", "code", "name", "neighborhood", "is_active"]


class UserMeSerializer(serializers.ModelSerializer):
    assigned_stores = StoreMinimalSerializer(many=True, read_only=True)
    is_superadmin = serializers.BooleanField(read_only=True)
    is_store_admin = serializers.BooleanField(read_only=True)
    is_cashier = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "role",
            "is_active",
            "is_superadmin",
            "is_store_admin",
            "is_cashier",
            "assigned_stores",
            "ui_preferences",
        ]


class LoginSerializer(serializers.Serializer):
    email = serializers.CharField(required=False, allow_blank=True)
    username = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        identifier = (attrs.get("email") or attrs.get("username") or "").strip()
        password = attrs.get("password") or ""
        if not identifier:
            raise serializers.ValidationError("Ingresa tu correo electrónico o usuario.")

        user_obj = (
            User.objects.filter(email__iexact=identifier).first()
            or User.objects.filter(username__iexact=identifier).first()
        )
        auth_username = user_obj.username if user_obj else identifier
        user = authenticate(username=auth_username, password=password)

        if not user:
            raise serializers.ValidationError("Correo o contraseña incorrectos.")
        if not user.is_active:
            raise serializers.ValidationError("Tu cuenta está desactivada.")
        attrs["user"] = user
        return attrs


class UserManageSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=8)
    assigned_store_ids = serializers.PrimaryKeyRelatedField(
        source="assigned_stores",
        queryset=Store.objects.all(),
        many=True,
        required=False,
    )
    assigned_stores = StoreMinimalSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "role",
            "is_active",
            "password",
            "assigned_store_ids",
            "assigned_stores",
            "last_login",
            "date_joined",
        ]
        read_only_fields = ["last_login", "date_joined"]

    def create(self, validated_data):
        stores = validated_data.pop("assigned_stores", [])
        password = validated_data.pop("password", None)
        if not password:
            raise serializers.ValidationError({"password": "La contraseña es requerida."})
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        if stores:
            user.assigned_stores.set(stores)
        return user

    def update(self, instance, validated_data):
        stores = validated_data.pop("assigned_stores", None)
        password = validated_data.pop("password", None)
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        if password:
            instance.set_password(password)
        instance.save()
        if stores is not None:
            instance.assigned_stores.set(stores)
        return instance
