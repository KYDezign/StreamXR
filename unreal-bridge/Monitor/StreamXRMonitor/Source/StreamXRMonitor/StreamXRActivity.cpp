#include "StreamXRActivity.h"
#include "HAL/FileManager.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/Paths.h"
#include "LevelEditor.h"
#include "ShaderCompiler.h"
#include "Framework/Docking/LayoutExtender.h"
#include "Framework/Docking/TabManager.h"
#include "Widgets/Docking/SDockTab.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Text/STextBlock.h"
#include "Styling/CoreStyle.h"
#include "Editor.h"
#include "Framework/Application/SlateApplication.h"
#include "Engine/World.h"
#include "Containers/Ticker.h"

#include "Widgets/Input/SButton.h"
#include "Framework/Notifications/NotificationManager.h"
#include "Widgets/SWindow.h"
#include "Layout/Children.h"
#include "Misc/ConfigCacheIni.h"
#include "StreamXRReview.h"
#include "UnrealClient.h"

namespace {
FString Pending,Health;
FString ProjectHealth(){
    const int32 Jobs=GShaderCompilingManager?GShaderCompilingManager->GetNumRemainingJobs():0;
    return Jobs>0?Health+FString::Printf(TEXT("\nКомпиляция шейдеров · осталось %d"),Jobs):Health;
}
int32 Pulses=0;
void ReadAlerts(const TSharedRef<SWidget>& W,bool& Import,bool& Shader){
    if(!W->GetVisibility().IsVisible())return;
    if(W->GetType()==FName(TEXT("STextBlock"))){
        const FString T=StaticCastSharedRef<STextBlock>(W)->GetText().ToString();
        Import|=T.Contains(TEXT("source content file"))||T.Contains(TEXT("Would you like to import"));
        Shader|=T.Contains(TEXT("Shader Model 6"));
    }
    if(auto* C=W->GetChildren())
        for(int32 I=0;I<C->Num();++I)ReadAlerts(C->GetChildAt(I),Import,Shader);
}
void Inspect(){
    bool Import=false,Shader=false;
    TArray<TSharedRef<SWindow>> Windows;
    FSlateNotificationManager::Get().GetWindows(Windows);
    for(const auto& W:Windows)ReadAlerts(W,Import,Shader);
    TArray<FString> Formats;
    GConfig->GetArray(TEXT("/Script/WindowsTargetPlatform.WindowsTargetSettings"),TEXT("D3D12TargetedShaderFormats"),Formats,GEngineIni);
    const FString Next=FString(Formats.Contains(TEXT("PCD3D_SM6"))?TEXT("D3D12 · SM6 в настройках"):TEXT("Проверьте SM6 для Nanite"))+
        (Shader?TEXT("  ·  UE требует SM6"):TEXT(""))+
        (Import?TEXT("\nUE ожидает решения об импорте файлов"):TEXT(""));
    if(Health!=Next){Health=Next;UE_LOG(LogTemp,Display,TEXT("StreamXR diagnostics %s"),*Health);}
}
FReply Queue(const TCHAR* Id){Pending=Id;return FReply::Handled();}
}
FString UStreamXRActivity::TakeRequest(){FString Result=Pending;Pending.Reset();return Result;}
FString UStreamXRActivity::Diagnostics(){Inspect();return ProjectHealth();}

namespace {
const FName MonitorId(TEXT("StreamXRActivityTab"));
FString Active;
double LastContact=-1, Started=0;
TArray<FString> Recent;
// A worker can be alive while Slate is suspended on the secure Windows desktop.
// Read-only, bounded status. This is not a channel for executing commands.
FString JobSummary, JobDetail, JobKey;
bool JobWarning=false;
void ReadWorker(){
    const FString Path=FPaths::Combine(FPaths::ProjectSavedDir(),TEXT("StreamXR"),TEXT("progress.json"));
    const int64 Size=IFileManager::Get().FileSize(*Path);
    if(Size<0){JobSummary.Reset();JobDetail.Reset();JobKey.Reset();return;}
    JobWarning=true;
    JobSummary=TEXT("Фоновая задача · нет корректной сводки");
    JobDetail.Reset();
    if(Size<2||Size>16384)return;
    TArray<uint8> Bytes;
    Bytes.SetNumUninitialized(static_cast<int32>(Size));
    {
        TUniquePtr<FArchive> Reader(IFileManager::Get().CreateFileReader(*Path,FILEREAD_Silent|FILEREAD_AllowWrite));
        if(!Reader||Reader->TotalSize()!=Size)return;
        Reader->Serialize(Bytes.GetData(),Size);
        if(Reader->IsError())return;
    }
    FUTF8ToTCHAR Utf8(reinterpret_cast<const ANSICHAR*>(Bytes.GetData()),Bytes.Num());
    const FString Text(Utf8.Length(),Utf8.Get());
    TSharedPtr<FJsonObject> Rec;
    if(!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Rec)||!Rec.IsValid())return;
    FString Project,State,Phase,Detail,Scope;
    double Updated=0,Start=0,Total=0,Done=0,Version=0;
    if(!Rec->TryGetNumberField(TEXT("schema"),Version)||Version!=1||
       !Rec->TryGetStringField(TEXT("project"),Project)||Project!=FApp::GetProjectName()||
       !Rec->TryGetStringField(TEXT("state"),State)||!Rec->TryGetStringField(TEXT("phase"),Phase)||
       !Rec->TryGetStringField(TEXT("detail"),Detail)||!Rec->TryGetStringField(TEXT("scope"),Scope)||
       !Rec->TryGetNumberField(TEXT("updated_unix"),Updated)||!Rec->TryGetNumberField(TEXT("started_unix"),Start)||
       !Rec->TryGetNumberField(TEXT("total"),Total)||!Rec->TryGetNumberField(TEXT("completed"),Done))return;
    const double Now=static_cast<double>(FDateTime::UtcNow().ToUnixTimestamp());
    const bool Running=State==TEXT("running");
    if((!Running&&State!=TEXT("failed")&&State!=TEXT("done")&&State!=TEXT("cancelled"))||
       (Scope!=TEXT("project")&&Scope!=TEXT("copy"))||!FMath::IsFinite(Total)||!FMath::IsFinite(Done)||
       !FMath::IsFinite(Start)||!FMath::IsFinite(Updated)||Start<1||Updated<Start||Updated>Now+10||
       Total<1||Total>1000||Done<0||Done>Total||(State==TEXT("done")&&Total!=Done))return;
    const bool Stale=Running&&Now-Updated>30;
    const FString Caption=Stale?TEXT("Нет свежего сигнала"):Running?TEXT("В работе"):
        State==TEXT("done")?TEXT("Завершено"):State==TEXT("failed")?TEXT("Ошибка"):TEXT("Отменено");
    JobWarning=Stale||State==TEXT("failed");
    const int64 Seconds=static_cast<int64>(FMath::Max(0.,(Running&&!Stale?Now:Updated)-Start));
    JobSummary=FString::Printf(TEXT("%s · %s   %.0f/%.0f   %lld:%02lld"),
        Scope==TEXT("copy")?TEXT("Рабочая копия"):TEXT("Фоновая задача"),*Caption,Done,Total,Seconds/60,Seconds%60);
    const FString Stamp=FDateTime::FromUnixTimestamp(static_cast<int64>(Updated)).ToString(TEXT("%H:%M:%S"));
    JobDetail=Phase.Left(96).Replace(TEXT("\n"),TEXT(" "))+TEXT("   ·   ")+Stamp+TEXT(" UTC\n")+
        Detail.Left(180).Replace(TEXT("\n"),TEXT(" ")).Replace(TEXT("\r"),TEXT(" "));
    const FString Key=FString::Printf(TEXT("%.0f|%s|%s|%.0f"),Start,*Caption,*Phase,Done);
    if(Key!=JobKey){
        JobKey=Key;
        Recent.Insert(FDateTime::Now().ToString(TEXT("%H:%M:%S"))+TEXT("   ")+JobSummary+TEXT("\n")+Phase.Left(96),0);
        if(Recent.Num()>12)Recent.SetNum(12);
        UE_LOG(LogTemp,Display,TEXT("StreamXR worker %s | %s"),*JobSummary,*Phase.Left(96));
    }
}
bool Online(){return LastContact>=0 && FPlatformTime::Seconds()-LastContact<8.;}
FText Status(){
    if(!Online())return FText::FromString(TEXT("Нет свежего сигнала от моста"));
    return FText::FromString(Active.IsEmpty()?FString(TEXT("На связи   ·   Ожидание команды")):
        FString::Printf(TEXT("%s   ·   %.1f с"),*Active,FPlatformTime::Seconds()-Started));
}
FText Context(){
    UWorld* World=GEditor?(GEditor->PlayWorld?GEditor->PlayWorld.Get():GEditor->GetEditorWorldContext().World()):nullptr;
    return FText::FromString(FString(FApp::GetProjectName())+TEXT("   /   ")+(World?World->GetMapName():TEXT("…"))+
        (GEditor&&GEditor->PlayWorld?TEXT("   ·   Play"):TEXT("   ·   Editor")));
}
}
void UStreamXRActivity::Publish(const FString& State,const FString& Operation,int32 ElapsedMs){
    if(State==TEXT("offline")){LastContact=-1;Active.Reset();return;}
    if(State==TEXT("heartbeat")){
        LastContact=FPlatformTime::Seconds();
        if(++Pulses==1)UE_LOG(LogTemp,Display,TEXT("StreamXR heartbeat and poll confirmed"));
        return;
    }
    if(State==TEXT("start")){Active=Operation;Started=FPlatformTime::Seconds();return;}
    if(State==TEXT("ok")||State==TEXT("error")){
        Recent.Insert(FDateTime::Now().ToString(TEXT("%H:%M:%S"))+TEXT("   ")+
            (State==TEXT("ok")?TEXT("Готово"):TEXT("Ошибка"))+TEXT("   ·   ")+Operation+
            FString::Printf(TEXT("   %d мс"),ElapsedMs),0);
        if(Recent.Num()>12)Recent.SetNum(12);
        Active.Reset();
    }
}
class FStreamXRMonitorModule : public IModuleInterface {
    TWeakPtr<SDockTab> Panel;
    FTSTicker::FDelegateHandle OpenHandle,WatchHandle;
    FString LastContext;
    int32 ReviewSeconds=0;
    bool ReviewDone=false;
    bool ReviewProof=false;
    int32 ReviewPlaySeconds=0;
    bool Watch(float){
        ReadWorker();
        // One UE viewport proof, only on an explicit review launch.
        // Does not capture the desktop or read other windows.
        if(ReviewProof&&GEditor&&GEditor->PlayWorld&&StreamXRReview::ReviewWorld()){
            ++ReviewPlaySeconds;
            if(ReviewPlaySeconds>=12&&!FScreenshotRequest::IsScreenshotRequested()){
                ReviewProof=false;
                const auto Path=FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()/TEXT("StreamXR/Orbit-PIE.png"));
                FScreenshotRequest::RequestScreenshot(Path,true,false);
                UE_LOG(LogTemp,Display,TEXT("STREAMXR_REVIEW requested UE viewport preview"));
            }
        }
        if(!ReviewDone&&StreamXRReview::Project()&&StreamXRReview::Requested(TEXT("Review"))){
            ++ReviewSeconds;
            UWorld* W=StreamXRReview::ReviewWorld();
            if(ReviewSeconds>120||(GEditor&&GEditor->IsPlaySessionInProgress())||(W&&W->GetOutermost()->IsDirty()))ReviewDone=true;
            else if(ReviewSeconds>=18&&W&&(!GShaderCompilingManager||!GShaderCompilingManager->GetNumRemainingJobs())){
                ReviewDone=StreamXRReview::Start();
                ReviewProof=ReviewDone&&StreamXRReview::Requested(TEXT("Proof"));
            }
        }
        Inspect();
        const FString Current=Context().ToString();
        if(Current!=LastContext){
            LastContext=Current;
            Recent.Insert(FDateTime::Now().ToString(TEXT("%H:%M:%S"))+TEXT("   UE · ")+Current,0);
            if(Recent.Num()>12)Recent.SetNum(12);
        }
        return true;
    }
    void Extend(FLayoutExtender& E){
        E.ExtendLayout(LevelEditorTabIds::LevelEditorSelectionDetails,ELayoutExtensionPosition::After,
            FTabManager::FTab(MonitorId,ETabState::OpenedTab));
    }
    TSharedRef<SDockTab> Spawn(const FSpawnTabArgs&){
        const auto Ink=FLinearColor::FromSRGBColor(FColor(228,240,250));
        const auto Muted=FLinearColor::FromSRGBColor(FColor(156,179,200));
        TSharedRef<SWidget> Preview=SNullWidget::NullWidget;
        if(StreamXRReview::Project())Preview=SNew(StreamXRReview::SGallery);
        TSharedRef<SDockTab> Tab=SNew(SDockTab).TabRole(ETabRole::NomadTab)
        [
            SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
            .BorderBackgroundColor(FLinearColor::FromSRGBColor(FColor(12,25,36))).Padding(14)
            [
                SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,8)
                [SNew(STextBlock).Text_Lambda([](){return Context();}).ColorAndOpacity(Muted).AutoWrapText(true)]
                +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,16)
                [SNew(STextBlock).Text_Lambda([](){return Status();}).AutoWrapText(true)
                    .Font(FCoreStyle::GetDefaultFontStyle("Bold",11))
                    .ColorAndOpacity_Lambda([](){return FSlateColor(FLinearColor::FromSRGBColor(Online()?FColor(136,219,140):FColor(226,181,108)));})]
                +SVerticalBox::Slot().AutoHeight()
                [SNew(SBorder).Padding(FMargin(10,8)).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
                    .Visibility_Lambda([](){return JobSummary.IsEmpty()?EVisibility::Collapsed:EVisibility::Visible;})
                    .BorderBackgroundColor(FLinearColor::FromSRGBColor(FColor(24,48,67)))
                    [SNew(SVerticalBox)
                        +SVerticalBox::Slot().AutoHeight()
                        [SNew(STextBlock).Text_Lambda([](){return FText::FromString(JobSummary);}).AutoWrapText(true)
                            .Font(FCoreStyle::GetDefaultFontStyle("Bold",10))
                            .ColorAndOpacity_Lambda([](){return FSlateColor(FLinearColor::FromSRGBColor(JobWarning?FColor(247,189,108):FColor(107,211,235)));})]
                        +SVerticalBox::Slot().AutoHeight().Padding(0,5,0,0)
                        [SNew(STextBlock).AutoWrapText(true).ColorAndOpacity(Ink).Text_Lambda([](){return FText::FromString(JobDetail);})]]]
                +SVerticalBox::Slot().AutoHeight().Padding(0,8,0,0)[Preview]
                +SVerticalBox::Slot().AutoHeight().Padding(0,8,0,7)
                [SNew(STextBlock).Text_Lambda([](){return FText::FromString(ProjectHealth());}).AutoWrapText(true).ColorAndOpacity(Ink)]
                +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,8)
                [SNew(STextBlock).Text_Lambda([](){return FText::FromString(!Pending.IsEmpty()?FString(TEXT("Ожидается ответ моста…")):
                    FString::Printf(TEXT("Опрос реле · %d   /   %s"),Pulses,LastContact<0?TEXT("нет связи"):*FString::Printf(TEXT("%.1f с назад"),FPlatformTime::Seconds()-LastContact)));}).ColorAndOpacity(Muted)]
                +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,12)
                [SNew(SHorizontalBox)
                    +SHorizontalBox::Slot().AutoWidth().Padding(0,0,6,0)
                    [SNew(SButton).Text(FText::FromString(TEXT("Проверить сцену"))).OnClicked_Lambda([](){Inspect();return Queue(TEXT("check"));})]
                    +SHorizontalBox::Slot().AutoWidth()
                    [SNew(SButton).Text(FText::FromString(TEXT("Переподключить"))).OnClicked_Lambda([](){return Queue(TEXT("reconnect"));})]]
                +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,8)
                [SNew(STextBlock).Text(FText::FromString(TEXT("Последние операции"))).ColorAndOpacity(Muted)]
                +SVerticalBox::Slot().FillHeight(1)
                [SNew(SScrollBox)+SScrollBox::Slot()
                    [SNew(STextBlock).AutoWrapText(true).ColorAndOpacity(Ink)
                    .Text_Lambda([](){return FText::FromString(Recent.IsEmpty()?FString(TEXT("Команд в этом сеансе ещё не было")):FString::Join(Recent,TEXT("\n\n")));})]]
            ]
        ];
        Panel=Tab;
        UE_LOG(LogTemp,Display,TEXT("StreamXR Monitor tab created"));
        return Tab;
    }
public:
    virtual void StartupModule() override {
        if(!GIsEditor||IsRunningCommandlet())return;
        auto& Level=FModuleManager::LoadModuleChecked<FLevelEditorModule>("LevelEditor");
        Level.OnRegisterLayoutExtensions().AddRaw(this,&FStreamXRMonitorModule::Extend);
        FGlobalTabmanager::Get()->RegisterNomadTabSpawner(MonitorId,FOnSpawnTab::CreateRaw(this,&FStreamXRMonitorModule::Spawn))
            .SetDisplayName(FText::FromString(TEXT("СТРИМ")));
        WatchHandle=FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateRaw(this,&FStreamXRMonitorModule::Watch),1.f);
        OpenHandle=FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([](float){
            auto& L=FModuleManager::GetModuleChecked<FLevelEditorModule>("LevelEditor");
            auto M=L.GetLevelEditorTabManager();
            if(!M.IsValid()||!L.GetFirstLevelEditor().IsValid())return true;
            M->TryInvokeTab(MonitorId);
            return false;
        }),1.f);
    }
    virtual void ShutdownModule() override {
        if(!GIsEditor||IsRunningCommandlet())return;
        FTSTicker::GetCoreTicker().RemoveTicker(WatchHandle);
        FTSTicker::GetCoreTicker().RemoveTicker(OpenHandle);
        if(auto* L=FModuleManager::GetModulePtr<FLevelEditorModule>("LevelEditor"))
            L->OnRegisterLayoutExtensions().RemoveAll(this);
        if(auto Tab=Panel.Pin())Tab->RequestCloseTab();
        if(FSlateApplication::IsInitialized())FGlobalTabmanager::Get()->UnregisterNomadTabSpawner(MonitorId);
    }
};
IMPLEMENT_MODULE(FStreamXRMonitorModule,StreamXRMonitor)
