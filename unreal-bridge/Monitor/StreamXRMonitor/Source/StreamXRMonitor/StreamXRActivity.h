#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "StreamXRActivity.generated.h"

UCLASS()
class STREAMXRMONITOR_API UStreamXRActivity : public UBlueprintFunctionLibrary {
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category="StreamXR")
    static FString TakeRequest();
    UFUNCTION(BlueprintCallable, Category="StreamXR")
    static FString Diagnostics();
    UFUNCTION(BlueprintCallable, Category="StreamXR")
    static void Publish(const FString& State,const FString& Operation,int32 ElapsedMs);
};
