#pragma once
// Editor-only gallery for the three locally rendered views. No paths from messages.
#include "Brushes/SlateDynamicImageBrush.h"
#include "Rendering/SlateRenderer.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Layout/SScaleBox.h"
#include "Widgets/Layout/SBox.h"
#include "PlayInEditorDataTypes.h"
#include "Misc/CommandLine.h"
#include "Misc/App.h"
#include "UObject/Package.h"

#include "HAL/FileManager.h"
#include "Misc/Paths.h"
#include "Misc/ConfigCacheIni.h"

namespace StreamXRReview {
// Only a local, opt-in editor profile. No path is taken from a model response.
struct FProfile {
    FString Map,Prefix,Legacy,Frames[3],Labels[3];
    bool Enabled=false;
    static bool Simple(const FString& Value){
        if(Value.IsEmpty() || Value.Len()>96)return false;
        for(TCHAR C:Value)if(!FChar::IsAlnum(C) && C!='_' && C!='-')return false;
        return true;
    }
    FProfile(){
        const FString File=FPaths::ProjectConfigDir()/TEXT("StreamXRReview.ini");
        const int64 Size=IFileManager::Get().FileSize(*File);
        if(Size<1 || Size>8192)return;
        FConfigFile Data;
        Data.Read(File);
        auto Field=[&Data](const TCHAR* Key){
            FString Value;
            Data.GetString(TEXT("Review"),Key,Value);
            return Value;
        };
        if(Field(TEXT("Project"))!=FApp::GetProjectName())return;
        Map=Field(TEXT("Map"));
        Prefix=Field(TEXT("FolderPrefix"));
        Legacy=Field(TEXT("LegacyFlagPrefix"));
        if(!Simple(Legacy))Legacy.Reset();
        if(!Map.StartsWith(TEXT("/Game/")) || Map.Contains(TEXT("..")) || !Simple(Prefix))return;
        for(int32 I=0;I<3;++I){
            Frames[I]=Field(*FString::Printf(TEXT("Frame%d"),I+1));
            Labels[I]=Field(*FString::Printf(TEXT("Label%d"),I+1));
            if(!Frames[I].EndsWith(TEXT(".png")) || !Simple(Frames[I].LeftChop(4))
                || Labels[I].IsEmpty() || Labels[I].Len()>32)return;
        }
        Enabled=true;
        UE_LOG(LogTemp,Display,TEXT("StreamXR review profile ready: %s, 3 frames"),*Map);
    }
};
inline const FProfile& Profile(){static const FProfile Data;return Data;}
inline bool Project(){return Profile().Enabled;}
inline bool Requested(const TCHAR* Mode){
    return Project() && (FParse::Param(FCommandLine::Get(),*(FString(TEXT("StreamXR"))+Mode))
        || (!Profile().Legacy.IsEmpty() && FParse::Param(FCommandLine::Get(),*(Profile().Legacy+Mode))));
}
inline UWorld* ReviewWorld(){
    UWorld* W=GEditor?GEditor->GetEditorWorldContext().World():nullptr;
    return Project()&&W&&W->GetOutermost()->GetName()==Profile().Map?W:nullptr;
}
inline bool Start(){
    if(!Project()||!ReviewWorld()||GEditor->IsPlaySessionInProgress()||GEditor->PlayWorld||FSlateApplication::Get().GetActiveModalWindow())return false;
    auto V=FModuleManager::GetModuleChecked<FLevelEditorModule>("LevelEditor").GetFirstActiveViewport();
    if(!V.IsValid())return false;
    FRequestPlaySessionParams Params;
    Params.DestinationSlateViewport=V;
    Params.bAllowOnlineSubsystem=false;
    GEditor->RequestPlaySession(Params);
    UE_LOG(LogTemp,Display,TEXT("STREAMXR_REVIEW requested PIE in the level viewport"));
    return true;
}
inline FString Folder(){
    const FString Live=FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()/TEXT("StreamXR/Preview"));
    auto& Files=IFileManager::Get();
    if(Files.FileExists(*(Live/Profile().Frames[0])))return Live;
    const FString Dir=FPaths::ConvertRelativePathToFull(FPaths::ProjectDir()/TEXT("Docs/Previews"));
    TArray<FString> Versions;
    Files.FindFiles(Versions,*(Dir/(Profile().Prefix+TEXT("*"))),false,true);
    Versions.Sort();
    for(int32 I=Versions.Num()-1;I>=0;--I){
        if(Files.FileExists(*(Dir/Versions[I]/Profile().Frames[0])))return Dir/Versions[I];
    }
    return Live;
}
class SGallery : public SCompoundWidget {
public:
    SLATE_BEGIN_ARGS(SGallery){} SLATE_END_ARGS()
    void Construct(const FArguments&){
        Refresh();
        ChildSlot[
            SNew(SVerticalBox)
            +SVerticalBox::Slot().AutoHeight().Padding(0,2,0,6)
            [SNew(SHorizontalBox)
                +SHorizontalBox::Slot().FillWidth(1)[Tab(0,*Profile().Labels[0])]
                +SHorizontalBox::Slot().FillWidth(1).Padding(4,0)[Tab(1,*Profile().Labels[1])]
                +SHorizontalBox::Slot().FillWidth(1)[Tab(2,*Profile().Labels[2])]]
            +SVerticalBox::Slot().AutoHeight()
            [SNew(SBox).MaxDesiredHeight(231.f)
                .Visibility_Lambda([this](){return Image.IsValid()?EVisibility::Visible:EVisibility::Collapsed;})
                [SNew(SScaleBox).Stretch(EStretch::ScaleToFit)
                    [SNew(SImage).Image_Lambda([this](){return Image.Get();})]]]
            +SVerticalBox::Slot().AutoHeight().Padding(0,6,0,8)
            [SNew(STextBlock).AutoWrapText(true)
                .ColorAndOpacity(FLinearColor::FromSRGBColor(FColor(156,179,200)))
                .Text_Lambda([this](){return FText::FromString(Info);})]
            +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,10)
            [SNew(SButton).HAlign(HAlign_Center)
                .IsEnabled_Lambda([](){return ReviewWorld()&&!GEditor->IsPlaySessionRequestQueued();})
                .Text_Lambda([](){return FText::FromString(!ReviewWorld()?TEXT("Откройте карту из настроек просмотра"):
                    GEditor->PlayWorld?TEXT("Завершить Play"):TEXT("Запустить карту в редакторе"));})
                .OnClicked_Lambda([](){
                    if(ReviewWorld()&&GEditor->PlayWorld)GEditor->RequestEndPlayMap();
                    else Start();
                    return FReply::Handled();
                })]
        ];
        RegisterActiveTimer(3.f,FWidgetActiveTimerDelegate::CreateSP(this,&SGallery::Poll));
    }
private:
    TSharedPtr<FSlateDynamicImageBrush> Image;
    int32 Selection=0;
    FString Info,Last;
    FDateTime Stamp;
    TSharedRef<SWidget> Tab(int32 Index,const TCHAR* Name){
        return SNew(SButton).HAlign(HAlign_Center).Text(FText::FromString(Name))
            .ButtonColorAndOpacity_Lambda([this,Index](){return FSlateColor(FLinearColor::FromSRGBColor(
                Selection==Index?FColor(43,126,167):FColor(43,65,84)));})
            .OnClicked_Lambda([this,Index](){Selection=Index;Refresh();return FReply::Handled();});
    }
    EActiveTimerReturnType Poll(double,float){Refresh();return EActiveTimerReturnType::Continue;}
    void Refresh(){
        FString File=Folder()/Profile().Frames[Selection];
        auto& Files=IFileManager::Get();
        auto Date=Files.GetTimeStamp(*File);
        if(File==Last&&Stamp==Date)return;
        Image.Reset();Last=File;Stamp=Date;
        Info=TEXT("Ожидается кадр из игры");
        const int64 Size=Files.FileSize(*File);
        if(Size<32||Size>32*1024*1024)return;
        uint8 Header[24];
        {
            TUniquePtr<FArchive> Reader(Files.CreateFileReader(*File,FILEREAD_Silent|FILEREAD_AllowWrite));
            if(!Reader||Reader->TotalSize()!=Size)return;
            Reader->Serialize(Header,sizeof(Header));
            if(Reader->IsError())return;
        }
        const uint8 Png[]={137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82};
        if(FMemory::Memcmp(Header,Png,sizeof(Png))||Header[16]||Header[17]||Header[18]>16||Header[20]||Header[21]||Header[22]>9)return;
        FName Resource(*File);
        auto Renderer=FSlateApplication::Get().GetRenderer();
        if(!Renderer)return;
        const FIntPoint Dim=Renderer->GenerateDynamicImageResource(Resource);
        if(Dim.X<=0||Dim.Y<=0)return;
        Image=MakeShared<FSlateDynamicImageBrush>(Resource,FVector2f(float(Dim.X),float(Dim.Y)));
        Info=FString::Printf(TEXT("Кадр из игры   ·   %d × %d   ·   %s"),Dim.X,Dim.Y,*Date.ToString(TEXT("%d.%m  %H:%M UTC")));
        UE_LOG(LogTemp,Display,TEXT("STREAMXR_REVIEW frame=%s size=%dx%d"),*Profile().Frames[Selection],Dim.X,Dim.Y);
    }
};
}
