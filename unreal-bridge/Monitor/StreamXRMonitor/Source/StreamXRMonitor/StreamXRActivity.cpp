#include "StreamXRActivity.h"
#include "LevelEditor.h"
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

namespace {
const FName MonitorId(TEXT("StreamXRActivityTab"));
FString Active;
double LastContact=-1, Started=0;
TArray<FString> Recent;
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
    LastContact=FPlatformTime::Seconds();
    if(State==TEXT("start")){Active=Operation;Started=LastContact;return;}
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
    FTSTicker::FDelegateHandle OpenHandle;
    void Extend(FLayoutExtender& E){
        E.ExtendLayout(LevelEditorTabIds::LevelEditorSelectionDetails,ELayoutExtensionPosition::After,
            FTabManager::FTab(MonitorId,ETabState::OpenedTab));
    }
    TSharedRef<SDockTab> Spawn(const FSpawnTabArgs&){
        const auto Ink=FLinearColor::FromSRGBColor(FColor(215,226,242));
        const auto Muted=FLinearColor::FromSRGBColor(FColor(169,182,203));
        TSharedRef<SDockTab> Tab=SNew(SDockTab).TabRole(ETabRole::NomadTab)
        [
            SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
            .BorderBackgroundColor(FLinearColor::FromSRGBColor(FColor(28,31,43))).Padding(14)
            [
                SNew(SVerticalBox)
                +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,8)
                [SNew(STextBlock).Text_Lambda([](){return Context();}).ColorAndOpacity(Muted).AutoWrapText(true)]
                +SVerticalBox::Slot().AutoHeight().Padding(0,0,0,16)
                [SNew(STextBlock).Text_Lambda([](){return Status();}).AutoWrapText(true)
                    .Font(FCoreStyle::GetDefaultFontStyle("Bold",11))
                    .ColorAndOpacity_Lambda([](){return FSlateColor(FLinearColor::FromSRGBColor(Online()?FColor(136,219,140):FColor(226,181,108)));})]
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
        FTSTicker::GetCoreTicker().RemoveTicker(OpenHandle);
        if(auto* L=FModuleManager::GetModulePtr<FLevelEditorModule>("LevelEditor"))
            L->OnRegisterLayoutExtensions().RemoveAll(this);
        if(auto Tab=Panel.Pin())Tab->RequestCloseTab();
        if(FSlateApplication::IsInitialized())FGlobalTabmanager::Get()->UnregisterNomadTabSpawner(MonitorId);
    }
};
IMPLEMENT_MODULE(FStreamXRMonitorModule,StreamXRMonitor)
