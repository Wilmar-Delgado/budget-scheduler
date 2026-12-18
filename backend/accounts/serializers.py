from django.contrib.auth import authenticate, get_user_model
from rest_framework import serializers

from .models import UserPreference

User = get_user_model()


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate(self, attrs):
        username = attrs["username"].strip()
        password = attrs["password"]
        user = authenticate(
            request=self.context.get("request"),
            username=username,
            password=password,
        )
        if user is None and "@" in username:
            try:
                matched = User.objects.get(email__iexact=username)
            except User.DoesNotExist:
                matched = None
            if matched is not None:
                user = authenticate(
                    request=self.context.get("request"),
                    username=matched.get_username(),
                    password=password,
                )
        if user is None or not user.is_active:
            raise serializers.ValidationError("Invalid username or password.")
        attrs["user"] = user
        return attrs


class UserSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    currency = serializers.SerializerMethodField()
    date_format = serializers.SerializerMethodField()
    timezone = serializers.SerializerMethodField()
    theme = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "display_name",
            "currency",
            "date_format",
            "timezone",
            "theme",
        ]

    def _preference(self, obj):
        preference = getattr(obj, "preference", None)
        if preference is None:
            preference = UserPreference(user=obj)
        return preference

    def get_display_name(self, obj):
        preference = self._preference(obj)
        if preference.display_name:
            return preference.display_name
        full_name = obj.get_full_name().strip()
        return full_name or obj.get_username()

    def get_currency(self, obj):
        return self._preference(obj).currency

    def get_date_format(self, obj):
        return self._preference(obj).date_format

    def get_timezone(self, obj):
        return self._preference(obj).timezone

    def get_theme(self, obj):
        return self._preference(obj).theme


class PreferenceSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)

    class Meta:
        model = UserPreference
        fields = [
            "display_name",
            "email",
            "currency",
            "date_format",
            "timezone",
            "theme",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["email"] = instance.user.email
        return data

    def update(self, instance, validated_data):
        email = validated_data.pop("email", None)
        instance = super().update(instance, validated_data)
        if email is not None:
            instance.user.email = email
            instance.user.save(update_fields=["email"])
        return instance
