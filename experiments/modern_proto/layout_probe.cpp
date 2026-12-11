// Independent ABI probe of the pinned, MIT-licensed Owsap schema headers.
// No game files, keys, or decoder bypass. Compile for Windows LLP64/ILP32.
#include <intrin.h>
#include <string_view>
#include <cstddef>
#include <cstdint>
#include <fstream>
#include <filesystem>
#include <iostream>
#include <cstring>
#include <type_traits>
#include <protos/item_proto.h>
#include <protos/mob_proto.h>

#define FIELD(T, F) std::cout << #T "\t" #F "\t" << offsetof(T,F) << '\t' << sizeof(((T*)nullptr)->F) << '\n'
static_assert(sizeof(long)==4);
static_assert(SCHEMA_VER_CURRENT==SCHEMA_VER_ENCODE(26,2,9));
static_assert(sizeof(ItemTable)==211);
static_assert(sizeof(MobTable)==292);
static_assert(sizeof(ItemLimit)==5 && sizeof(ItemApply)==6 && sizeof(MobSkillLevel)==5);
static_assert(ITEM_APPLY_MAX_NUM==4 && ITEM_VALUES_MAX_NUM==12 && ITEM_SOCKET_MAX_NUM==7);
static_assert(std::is_standard_layout_v<ItemTable> && std::is_standard_layout_v<MobTable>);

int main(int argc, char** argv) {
    if (argc!=2) return 2;
    std::cout << "schema\t" << SCHEMA_VER_STRING << '\t' << VERSION_STRING << '\n';
    std::cout << "record\tItemTable\t" << sizeof(ItemTable) << '\n';
    FIELD(ItemTable,vnum); FIELD(ItemTable,vnum_range); FIELD(ItemTable,name); FIELD(ItemTable,locale_name);
    FIELD(ItemTable,type); FIELD(ItemTable,subtype); FIELD(ItemTable,weight); FIELD(ItemTable,size);
    FIELD(ItemTable,anti_flags); FIELD(ItemTable,flags); FIELD(ItemTable,wear_flags); FIELD(ItemTable,immune_flags);
    FIELD(ItemTable,shop_buy_price); FIELD(ItemTable,shop_sell_price); FIELD(ItemTable,limits);
    FIELD(ItemTable,applies); FIELD(ItemTable,values); FIELD(ItemTable,sockets);
    FIELD(ItemTable,refined_vnum); FIELD(ItemTable,refine_set); FIELD(ItemTable,material67);
    FIELD(ItemTable,alter_to_magic_item_pct); FIELD(ItemTable,specular); FIELD(ItemTable,gain_socket_pct);
    FIELD(ItemTable,mask_type); FIELD(ItemTable,mask_subtype);
    std::cout << "record\tMobTable\t" << sizeof(MobTable) << '\n';
    FIELD(MobTable,vnum); FIELD(MobTable,name); FIELD(MobTable,locale_name);
    FIELD(MobTable,type); FIELD(MobTable,rank); FIELD(MobTable,battle_type); FIELD(MobTable,level);
    FIELD(MobTable,scale); FIELD(MobTable,size); FIELD(MobTable,gold_min); FIELD(MobTable,gold_max);
    FIELD(MobTable,exp); FIELD(MobTable,sungma_exp); FIELD(MobTable,max_hp);
    FIELD(MobTable,regen_cycle); FIELD(MobTable,regen_percent); FIELD(MobTable,def);
    FIELD(MobTable,ai_flags); FIELD(MobTable,race_flags); FIELD(MobTable,immune_flags);
    FIELD(MobTable,str); FIELD(MobTable,dex); FIELD(MobTable,con); FIELD(MobTable,iq);
    FIELD(MobTable,sungma_str); FIELD(MobTable,sungma_dex); FIELD(MobTable,damage_range);
    FIELD(MobTable,attack_speed); FIELD(MobTable,moving_speed); FIELD(MobTable,aggressive_hp_pct);
    FIELD(MobTable,aggressive_sight); FIELD(MobTable,attack_range); FIELD(MobTable,enchants); FIELD(MobTable,resists);
    FIELD(MobTable,elements); FIELD(MobTable,resist_dark); FIELD(MobTable,resist_ice); FIELD(MobTable,resist_earth);
    FIELD(MobTable,resurrection_vnum); FIELD(MobTable,drop_item_vnum); FIELD(MobTable,mount_capacity);
    FIELD(MobTable,onclick_type); FIELD(MobTable,empire); FIELD(MobTable,folder);
    FIELD(MobTable,damage_multiply); FIELD(MobTable,summon_vnum); FIELD(MobTable,drain_sp);
    FIELD(MobTable,monster_color); FIELD(MobTable,polymorph_item_vnum); FIELD(MobTable,skills);
    FIELD(MobTable,berserk_point); FIELD(MobTable,stoneskin_point); FIELD(MobTable,godspeed_point);
    FIELD(MobTable,deathblow_point); FIELD(MobTable,revive_point); FIELD(MobTable,healer_point);
    FIELD(MobTable,reduce_att_speed_point); FIELD(MobTable,reduce_cast_speed_point); FIELD(MobTable,reduce_hp_regen_point);
    FIELD(MobTable,hit_range); FIELD(MobTable,sungma_con); FIELD(MobTable,sungma_iq); FIELD(MobTable,unknown_data2);
    // Independently compiled binary fixtures; intentionally not game data.
    ItemTable item{};
    item.vnum=70001; item.vnum_range=4; item.weight=2; item.size=3;
    std::memcpy(item.name,"fixture",7);
    item.locale_name[0]=char(0xe9);
    item.applies[3].type=321; item.applies[3].value=-123;
    for(int i=0;i<12;++i) item.values[i]=100+i;
    for(int i=0;i<7;++i) item.sockets[i]=-10-i;
    item.material67=90001; item.mask_type=3; item.mask_subtype=4;
    MobTable mob{};
    mob.vnum=80001; mob.scale=125; mob.sungma_exp=987654;
    mob.ai_flags[0]=1; mob.ai_flags[1]=0x80000000u;
    mob.sungma_str=31; mob.sungma_dex=32; mob.sungma_con=33; mob.sungma_iq=34;
    mob.hit_range=100000; mob.unknown_data2=0xaabbccddu;
    mob.resists[0]=-7; mob.elements[5]=12; mob.damage_multiply=1.25f;
    mob.skills[4].vnum=300; mob.skills[4].level=21;
    const auto out=std::filesystem::path(argv[1]);
    std::ofstream items(out/"item.clear",std::ios::binary);
    items.write(reinterpret_cast<const char*>(&item),sizeof item);
    std::ofstream mobs(out/"mob.clear",std::ios::binary);
    mobs.write(reinterpret_cast<const char*>(&mob),sizeof mob);
    return items.good()&&mobs.good()?0:3;
}
