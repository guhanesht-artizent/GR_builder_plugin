using System.ComponentModel;

namespace Demo.Api;

public enum TceApiEndpoints
{
    [Description("users")]
    Users,

    [Description("users/subscription")]
    UserSubscription,
}
