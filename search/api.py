from django.db.models import Q
from django.http import JsonResponse

from rest_framework.decorators import api_view, authentication_classes, permission_classes

from account.models import User
from account.serializers import UserSerializer
from post.models import Post
from post.serializers import PostSerializer


@api_view(['POST'])
def search(request):
    data = request.data
    query = data['query']
    user_ids = [request.user.id]

    for user in request.user.friends.all():
        if user.tld == request.user.tld:
            user_ids.append(user.id)

    users = User.objects.filter(name__icontains=query, is_active=True, tld=request.user.tld)
    users_serializer = UserSerializer(users, many=True)

    posts = Post.objects.filter(
        Q(body__icontains=query, is_private=False, created_by__tld=request.user.tld) |
        Q(created_by_id__in=list(user_ids),is_private=True, body__icontains=query, created_by__tld=request.user.tld)
    )

    posts_serializer = PostSerializer(posts, many=True)

    return JsonResponse({
        'users': users_serializer.data,
        'posts': posts_serializer.data
    }, safe=False)