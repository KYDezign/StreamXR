using UnrealBuildTool;
public class StreamXRMonitor : ModuleRules {
    public StreamXRMonitor(ReadOnlyTargetRules Target) : base(Target) {
        PCHUsage=PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[]{"Core","CoreUObject","Engine"});
        PrivateDependencyModuleNames.AddRange(new[]{"Slate","SlateCore","LevelEditor","UnrealEd","Json"});
    }
}
